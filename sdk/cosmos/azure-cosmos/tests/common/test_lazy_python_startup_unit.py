# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Unit tests for the old connection's account setup, which runs only when it is needed
(no network).

A client on the current request path still creates the old connection object, but it
does not read the account or set up the old connection when the client starts. That
setup runs the first time an old-connection request needs it, and only once. These
tests use the real connection classes with the account lookup and HTTP pipeline
replaced by mocks.
"""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from azure.core.utils import CaseInsensitiveDict

from azure.cosmos import _cosmos_client_connection as sync_connection
from azure.cosmos import cosmos_client as sync_client
from azure.cosmos.aio import _cosmos_client as async_client
from azure.cosmos.aio import _cosmos_client_connection_async as async_connection
from azure.cosmos._backend.legacy import LEGACY_BACKEND
from azure.cosmos.aio._backend.legacy import ASYNC_LEGACY_BACKEND
from azure.cosmos.documents import DatabaseAccount
from common.test_connection_free_items_unit import FakeSender, AsyncFakeSender


def make_client(monkeypatch, async_mode, request_path="rust", consistency=None):
    """Build a client whose account lookup and HTTP pipeline are mocks.

    `request_path` is "rust" for the current request path (using a fake sender) or
    "core-python" for the old request path. Returns the client, its old connection,
    the mocked endpoint manager, the mocked pipeline and the account that the
    manager returns.
    """
    account = DatabaseAccount()
    account.ConsistencyPolicy = {"defaultConsistencyLevel": "Session"}
    call = AsyncMock if async_mode else MagicMock
    manager = MagicMock()
    manager._GetDatabaseAccount = call(return_value=account)
    manager.force_refresh_on_startup = call()
    manager.close = call()
    pipeline = MagicMock()
    if async_mode:
        pipeline.__aenter__ = AsyncMock()
        pipeline.__aexit__ = AsyncMock()
    module = async_connection if async_mode else sync_connection
    client_module = async_client if async_mode else sync_client
    manager_name = "_GlobalPartitionEndpointManagerForPerPartitionAutomaticFailover"
    if async_mode:
        manager_name += "Async"
    monkeypatch.setattr(module, manager_name, MagicMock(return_value=manager))
    monkeypatch.setattr(
        module, "AsyncPipelineClient" if async_mode else "PipelineClient",
        MagicMock(return_value=pipeline),
    )
    if request_path == "rust":
        adapter = AsyncFakeSender() if async_mode else FakeSender()
        adapter.name = "rust"
    else:
        adapter = ASYNC_LEGACY_BACKEND if async_mode else LEGACY_BACKEND
    monkeypatch.setattr(
        client_module, "make_async_backend" if async_mode else "make_backend",
        MagicMock(return_value=adapter),
    )
    client = client_module.CosmosClient(
        "https://lazy-startup.invalid", "ZmFrZQ==",
        _backend=request_path, consistency_level=consistency,
    )
    return SimpleNamespace(client=client, connection=client.client_connection,
                           manager=manager, pipeline=pipeline, account=account)


@pytest.mark.parametrize("async_mode", [False, True])
def test_current_path_startup_and_item_read_skip_old_connection_setup_rust(monkeypatch, async_mode):
    """On the current request path, opening the client and reading an item do not set
    up the old connection.

    The account is not read, the endpoint refresh does not run, setup is not marked
    complete, and no session object is created.
    """
    env = make_client(monkeypatch, async_mode)
    container = env.client.get_database_client("sales").get_container_client("orders")

    async def run():
        async with env.client:
            assert (await container.read_item("x", partition_key="p"))["id"] == "x"

    if async_mode:
        asyncio.run(run())
    else:
        with env.client:
            assert container.read_item("x", partition_key="p")["id"] == "x"
    env.manager._GetDatabaseAccount.assert_not_called()
    env.manager.force_refresh_on_startup.assert_not_called()
    assert not env.connection._setup_complete
    assert env.connection.session is None


@pytest.mark.parametrize("async_mode", [False, True])
@pytest.mark.parametrize("request_path", ["core-python", "rust"], ids=["old", "current"])
@pytest.mark.parametrize("consistency", [None, "Eventual"])
def test_first_old_connection_request_runs_setup_and_later_requests_reuse_it_rust(
    monkeypatch, async_mode, request_path, consistency,
):
    """The old connection's setup runs once, and later requests reuse it.

    On the old request path, setup has already run by the time the client is opened.
    On the current request path, it runs on the first old-connection request. Either
    way the account is read once, and both requests:

    * run after setup is complete;
    * send the expected consistency level (the one given, or else the account's
      "Session" default);
    * use the same session object.

    A session object exists only for Session consistency.
    """
    env = make_client(monkeypatch, async_mode, request_path, consistency)
    expected_consistency = consistency or "Session"
    sessions = []

    def send(path, request, headers, **kwargs):
        assert env.connection._setup_complete
        assert headers["x-ms-consistency-level"] == expected_consistency
        sessions.append(env.connection.session)
        return {"id": "offer"}, CaseInsensitiveDict()

    transport = AsyncMock(side_effect=send) if async_mode else MagicMock(side_effect=send)
    monkeypatch.setattr(env.connection, "_CosmosClientConnection__Get", transport)
    if request_path == "rust":
        env.manager._GetDatabaseAccount.assert_not_called()

    async def run():
        async with env.client:
            assert env.manager._GetDatabaseAccount.call_count == (request_path == "core-python")
            for _ in range(2):
                assert (await env.connection.Read("offers/id/", "offers", "id", None))["id"] == "offer"

    if async_mode:
        asyncio.run(run())
    else:
        with env.client:
            for _ in range(2):
                assert env.connection.Read("offers/id/", "offers", "id", None)["id"] == "offer"
    env.manager._GetDatabaseAccount.assert_called_once()
    env.manager.force_refresh_on_startup.assert_called_once_with(env.account)
    assert sessions[0] is sessions[1]
    assert (sessions[0] is not None) == (expected_consistency == "Session")


@pytest.mark.parametrize("async_mode", [False, True])
@pytest.mark.parametrize("override", [None, "Eventual"])
def test_first_old_connection_request_adds_setup_defaults_without_changing_caller_headers_rust(
    monkeypatch, async_mode, override,
):
    """The first old-connection request adds the setup defaults to its headers without
    changing the caller's headers.

    The request sends the caller's own header and the consistency level (the
    caller's override, or else the account's "Session" default). The session object
    exists by the time the request is sent, and the caller's header dictionary is
    unchanged afterwards.
    """
    env = make_client(monkeypatch, async_mode)
    initial_headers = {"x-example": "retained"}
    if override:
        initial_headers["x-ms-consistency-level"] = override
    original = initial_headers.copy()

    def send(path, request, headers, **kwargs):
        assert env.connection.session is not None
        assert headers["x-ms-consistency-level"] == (override or "Session")
        assert headers["x-example"] == "retained"
        return {"id": "offer"}, CaseInsensitiveDict()

    transport = AsyncMock(side_effect=send) if async_mode else MagicMock(side_effect=send)
    monkeypatch.setattr(env.connection, "_CosmosClientConnection__Get", transport)

    async def run():
        async with env.client:
            await env.connection.Read("offers/id", "offers", "id", initial_headers)

    if async_mode:
        asyncio.run(run())
    else:
        with env.client:
            env.connection.Read("offers/id", "offers", "id", initial_headers)
    assert initial_headers == original
    transport.assert_called_once()


@pytest.mark.parametrize("async_mode", [False, True])
@pytest.mark.parametrize("query", [False, True])
@pytest.mark.parametrize("override", [None, "Eventual"])
@pytest.mark.parametrize("use_old_request_path", [False, True])
def test_old_connection_feed_runs_setup_before_preparing_headers_rust(
    monkeypatch, async_mode, query, override, use_old_request_path,
):
    """An old-connection feed runs setup before preparing its headers, but only when
    the feed is sent on the old request path.

    * When the old request path is chosen for the feed, setup is complete and a
      session object exists before each request. The headers carry the caller's
      header and the expected consistency level. Reading the feed twice sends two
      requests and reads the account once.
    * Otherwise the feed raises NotImplementedError before setup runs, and nothing
      is sent.

    Both reads and queries are covered.
    """
    env = make_client(monkeypatch, async_mode)
    initial_headers = {"x-example": "retained"}
    if override:
        initial_headers["x-ms-consistency-level"] = override
    seen = []

    def send(*args, **kwargs):
        headers = args[-1]
        assert env.connection._setup_complete
        assert env.connection.session is not None
        assert headers["x-ms-consistency-level"] == (override or "Session")
        assert headers["x-example"] == "retained"
        seen.append(headers)
        return {"Offers": []}, CaseInsensitiveDict()

    transport = AsyncMock(side_effect=send) if async_mode else MagicMock(side_effect=send)
    monkeypatch.setattr(
        env.connection, "_CosmosClientConnection__Post" if query else "_CosmosClientConnection__Get",
        transport,
    )

    def feed():
        options = {"initialHeaders": initial_headers}
        kwargs = {}
        if use_old_request_path:
            kwargs["_feed_backend"] = ASYNC_LEGACY_BACKEND if async_mode else LEGACY_BACKEND
        return env.connection.QueryOffers("SELECT * FROM c" if query else None, options=options, **kwargs)

    async def run():
        async with env.client:
            for _ in range(2):
                assert [item async for item in feed()] == []

    if not use_old_request_path:
        with pytest.raises(NotImplementedError, match="legacy Python"):
            if async_mode:
                asyncio.run(run())
            else:
                with env.client:
                    list(feed())
        env.manager._GetDatabaseAccount.assert_not_called()
        transport.assert_not_called()
        assert not env.connection._setup_complete
        return

    if async_mode:
        asyncio.run(run())
    else:
        with env.client:
            for _ in range(2):
                assert list(feed()) == []
    assert len(seen) == 2
    env.manager._GetDatabaseAccount.assert_called_once()


@pytest.mark.parametrize("async_mode", [False, True])
def test_unsupported_throughput_request_skips_old_connection_setup_rust(monkeypatch, async_mode):
    """An unsupported throughput request fails before the old connection is set up.

    The request is marked as unsupported, so it raises NotImplementedError without
    building a request or processing a response. The account is not read and nothing
    is sent.
    """
    from azure.cosmos._backend.capabilities import OperationRouting
    from azure.cosmos._backend.operations import OP_GET_THROUGHPUT
    from azure.cosmos._backend.cosmos_backend import CosmosBackend
    from azure.cosmos.aio._backend.cosmos_backend import AsyncCosmosBackend

    env = make_client(monkeypatch, async_mode)

    def send(path, request, headers, **kwargs):
        assert env.connection._setup_complete
        assert headers["x-ms-consistency-level"] == "Session"
        return {"id": "offer"}, CaseInsensitiveDict()

    transport = AsyncMock(side_effect=send) if async_mode else MagicMock(side_effect=send)
    monkeypatch.setattr(env.connection, "_CosmosClientConnection__Get", transport)
    options = dict(
        routing=OperationRouting(OP_GET_THROUGHPUT, supported=False),
        build_request=MagicMock(side_effect=AssertionError("unsupported requests must fail before building")),
        process_response=MagicMock(side_effect=AssertionError("unsupported requests have no response to process")),
        legacy_call=lambda: env.connection.Read("offers/id", "offers", "id", None),
    )

    async def run():
        async with env.client:
            with pytest.raises(NotImplementedError, match="legacy Python"):
                await AsyncCosmosBackend.run_operation(env.client._adapter, **options)

    if async_mode:
        asyncio.run(run())
    else:
        with env.client:
            with pytest.raises(NotImplementedError, match="legacy Python"):
                CosmosBackend.run_operation(env.client._adapter, **options)
    env.manager._GetDatabaseAccount.assert_not_called()
    transport.assert_not_called()


@pytest.mark.parametrize("async_mode", [False, True])
@pytest.mark.parametrize(
    "operation,kwargs,old_method",
    [
        ("list_conflicts", {}, "ReadConflicts"),
        ("query_conflicts", {"query": "SELECT * FROM c"}, "QueryConflicts"),
        ("get_conflict", {"conflict": "conflict-1", "partition_key": "p"}, "ReadConflict"),
        ("delete_conflict", {"conflict": "conflict-1", "partition_key": "p"}, "DeleteConflict"),
    ],
)
def test_unsupported_conflict_operations_skip_old_connection_rust(
    monkeypatch, async_mode, operation, kwargs, old_method,
):
    """Conflict operations, which are not supported, fail without touching the old
    connection.

    List, query, get and delete each raise NotImplementedError naming the operation.
    The old conflict method is not called, the container properties are not read,
    the account is not read, and the response hook does not run.
    """
    env = make_client(monkeypatch, async_mode)
    container = env.client.get_database_client("sales").get_container_client("orders")
    old_call = MagicMock(side_effect=AssertionError("must not call the old conflict method"))
    metadata = MagicMock(side_effect=AssertionError("must reject before metadata lookup"))
    monkeypatch.setattr(env.connection, old_method, old_call)
    monkeypatch.setattr(container, "_get_properties_with_options", metadata)
    hook = MagicMock()

    with pytest.raises(NotImplementedError, match=f"{operation}.*no legacy fallback"):
        result = getattr(container, operation)(**kwargs, response_hook=hook)
        if async_mode and operation in ("get_conflict", "delete_conflict"):
            asyncio.run(result)

    env.manager._GetDatabaseAccount.assert_not_called()
    old_call.assert_not_called()
    metadata.assert_not_called()
    hook.assert_not_called()


@pytest.mark.parametrize("async_mode", [False, True])
def test_concurrent_old_connection_setup_runs_once_rust(monkeypatch, async_mode):
    """Several callers starting setup at the same time share one setup run.

    Four callers start setup together (threads for sync, tasks for async) while the
    account read is held open. The account is read once, the endpoint refresh runs
    once, and setup ends up complete.
    """
    env = make_client(monkeypatch, async_mode)

    async def run():
        started, finish = asyncio.Event(), asyncio.Event()

        async def fetch(**kwargs):
            started.set()
            await finish.wait()
            return env.account

        env.manager._GetDatabaseAccount.side_effect = fetch
        tasks = [asyncio.create_task(env.connection._setup()) for _ in range(4)]
        await asyncio.wait_for(started.wait(), timeout=5)
        finish.set()
        try:
            await asyncio.wait_for(asyncio.gather(*tasks), timeout=5)
        finally:
            await env.client.close()

    if async_mode:
        asyncio.run(run())
    else:
        import threading
        started, finish = threading.Event(), threading.Event()

        def fetch(**kwargs):
            started.set()
            assert finish.wait(5)
            return env.account

        env.manager._GetDatabaseAccount.side_effect = fetch
        try:
            with ThreadPoolExecutor(max_workers=4) as pool:
                futures = [pool.submit(env.connection._setup) for _ in range(4)]
                assert started.wait(5)
                finish.set()
                for future in futures:
                    future.result(timeout=5)
        finally:
            finish.set()
            env.client.close()
    env.manager._GetDatabaseAccount.assert_called_once()
    env.manager.force_refresh_on_startup.assert_called_once()
    assert env.connection._setup_complete


@pytest.mark.parametrize("async_mode", [False, True])
@pytest.mark.parametrize("stage", ["account", "refresh"])
def test_failed_setup_is_not_marked_complete_and_can_be_retried_rust(monkeypatch, async_mode, stage):
    """If setup fails, it is not marked complete and the next call tries again.

    The failure comes either from the account read or from the endpoint refresh.
    Afterwards setup is not marked complete (and on async the account is not saved).
    The next call succeeds, so the account is read twice in total.
    """
    env = make_client(monkeypatch, async_mode)
    call = env.manager._GetDatabaseAccount if stage == "account" else env.manager.force_refresh_on_startup
    call.side_effect = [RuntimeError("setup failed"), env.account if stage == "account" else None]

    async def run():
        try:
            with pytest.raises(RuntimeError, match="setup failed"):
                await env.connection._setup()
            assert not env.connection._setup_complete
            assert "database_account" not in env.connection._setup_kwargs
            await env.connection._setup()
        finally:
            await env.client.close()

    if async_mode:
        asyncio.run(run())
    else:
        try:
            with pytest.raises(RuntimeError, match="setup failed"):
                env.connection._setup()
            assert not env.connection._setup_complete
            env.connection._setup()
        finally:
            env.client.close()
    assert env.connection._setup_complete
    assert env.manager._GetDatabaseAccount.call_count == 2


def test_cancelled_old_connection_setup_can_be_retried_rust(monkeypatch):
    """If async setup is cancelled, it is not marked complete and the next call tries
    again.

    The endpoint refresh is cancelled the first time. Setup is not marked complete
    and the account is not saved. The next call succeeds, so the account is read
    twice in total.
    """
    env = make_client(monkeypatch, True)
    env.manager.force_refresh_on_startup.side_effect = [asyncio.CancelledError(), None]

    async def run():
        try:
            with pytest.raises(asyncio.CancelledError):
                await env.connection._setup()
            assert not env.connection._setup_complete
            assert "database_account" not in env.connection._setup_kwargs
            await env.connection._setup()
        finally:
            await env.client.close()

    asyncio.run(run())
    assert env.connection._setup_complete
    assert env.manager._GetDatabaseAccount.call_count == 2
