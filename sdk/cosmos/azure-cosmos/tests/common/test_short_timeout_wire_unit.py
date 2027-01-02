# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check timeouts below one second. A short timeout returns control to the app at about that time,
and a timeout of zero sends nothing.
"""

import asyncio
import os
import subprocess
import threading
import time

import pytest

from common.local_cosmos_server import item_response, local_cosmos_server
from common.sdk_subprocess import sdk_python_command

ORDER = {"id": "order-42", "pk": "customer-17"}
TIMEOUT = 0.25
REPLY_DELAY = 3


@pytest.mark.parametrize("surface", ["sync", "async"])
@pytest.mark.parametrize("setting", ["client", "call"])
def test_short_timeout_ends_a_slow_operation(surface, setting):
    """The service takes three seconds to reply. With a timeout of 250 ms on the client or on the
    call, each operation raises ``CosmosClientTimeoutError`` in well under a second.
    """
    _run("_time_out_slow_operations", surface, setting)


@pytest.mark.parametrize("surface", ["sync", "async"])
@pytest.mark.parametrize("setting", ["client", "call"])
def test_zero_timeout_sends_nothing(surface, setting):
    """An app that has used up its time passes ``timeout=0``. Each operation raises
    ``CosmosClientTimeoutError`` and sends no request, so a write can't be saved.
    """
    _run("_send_nothing_with_zero_timeout", surface, setting)


def _run(scenario, surface, setting):
    result = subprocess.run(
        sdk_python_command(
            "from common.test_short_timeout_wire_unit import _main; _main(*sys.argv[1:])",
            scenario, surface, setting,
        ),
        env={**os.environ, "AZURE_COSMOS_CONNECTION_POOL_IS_HTTP2_ALLOWED": "false"},
        capture_output=True, text=True, timeout=40, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def _main(scenario, surface, setting):
    asyncio.run(globals()[scenario](surface, setting))


async def _time_out_slow_operations(surface, setting):
    from contextlib import AsyncExitStack
    from azure.cosmos import ConnectionPoolOptions, CosmosClient, CosmosRuntime
    from azure.cosmos.aio import CosmosClient as AsyncClient
    from azure.cosmos.exceptions import CosmosClientTimeoutError

    slow, finished = threading.Event(), threading.Event()

    def respond(request):
        if slow.is_set():
            finished.wait(REPLY_DELAY)
        if request.method == "GET" and "/docs/" in request.path:
            return 200, ORDER
        return item_response(request)

    async def finish(result):
        return await result if surface == "async" else result

    async def query(container, **options):
        items = container.query_items("SELECT * FROM c", partition_key=ORDER["pk"], **options)
        return [item async for item in items] if surface == "async" else list(items)

    with local_cosmos_server(respond) as server:
        runtime = CosmosRuntime.create(connection_pool=ConnectionPoolOptions(proxy_allowed=False))
        settings = {"runtime": runtime, **({"timeout": TIMEOUT} if setting == "client" else {})}
        options = {"timeout": TIMEOUT} if setting == "call" else {}
        async with AsyncExitStack() as stack:
            if surface == "async":
                client = await stack.enter_async_context(AsyncClient(server.endpoint, "ZmFrZQ==", **settings))
            else:
                client = stack.enter_context(CosmosClient(server.endpoint, "ZmFrZQ==", **settings))
            database = client.get_database_client("db")
            container = database.get_container_client("coll")
            # Connect with a longer timeout first, so that only the slow replies are timed.
            await finish(container.read_item(ORDER["id"], ORDER["pk"], timeout=10))
            slow.set()
            try:
                for name, call in (
                    ("read_item", lambda: finish(container.read_item(ORDER["id"], ORDER["pk"], **options))),
                    ("create_item", lambda: finish(container.create_item(ORDER, **options))),
                    ("query_items", lambda: query(container, **options)),
                    ("read database", lambda: finish(database.read(**options))),
                ):
                    sent = len(server.requests)
                    started = time.monotonic()
                    with pytest.raises(CosmosClientTimeoutError):
                        await call()
                    elapsed = time.monotonic() - started
                    print(f"{name}: {elapsed:.3f}")
                    assert TIMEOUT - 0.05 <= elapsed < 0.9, f"{name} took {elapsed:.2f} seconds"
                    assert len(server.requests) > sent, f"{name} never reached the service"
            finally:
                finished.set()


async def _send_nothing_with_zero_timeout(surface, setting):
    from contextlib import AsyncExitStack
    from azure.cosmos import ConnectionPoolOptions, CosmosClient, CosmosRuntime, PartitionKey
    from azure.cosmos.aio import CosmosClient as AsyncClient
    from azure.cosmos.exceptions import CosmosClientTimeoutError

    async def run(result):
        if surface == "sync":
            return result if isinstance(result, (dict, list)) else list(result)
        return [entry async for entry in result] if hasattr(result, "__aiter__") else await result

    with local_cosmos_server(item_response) as server:
        runtime = CosmosRuntime.create(connection_pool=ConnectionPoolOptions(proxy_allowed=False))
        settings = {"runtime": runtime, **({"timeout": 0} if setting == "client" else {})}
        options = {"timeout": 0} if setting == "call" else {}
        async with AsyncExitStack() as stack:
            if surface == "async":
                client = await stack.enter_async_context(AsyncClient(server.endpoint, "ZmFrZQ==", **settings))
            else:
                client = stack.enter_context(CosmosClient(server.endpoint, "ZmFrZQ==", **settings))
            database = client.get_database_client("db")
            container = database.get_container_client("coll")
            item_id, key = ORDER["id"], ORDER["pk"]
            patch = [{"op": "set", "path": "/status", "value": "Shipped"}]
            operations = {
                "read_item": lambda: container.read_item(item_id, key, **options),
                "read_items": lambda: container.read_items([(item_id, key)], **options),
                "create_item": lambda: container.create_item(ORDER, **options),
                "upsert_item": lambda: container.upsert_item(ORDER, **options),
                "replace_item": lambda: container.replace_item(item_id, ORDER, **options),
                "patch_item": lambda: container.patch_item(item_id, key, patch, **options),
                "delete_item": lambda: container.delete_item(item_id, key, **options),
                "execute_item_batch": lambda: container.execute_item_batch([("create", (ORDER,))], key, **options),
                "query_items": lambda: container.query_items("SELECT * FROM c", partition_key=key, **options),
                "query_items_change_feed": lambda: container.query_items_change_feed(**options),
                "read_feed_ranges": lambda: container.read_feed_ranges(**options),
                "read container": lambda: container.read(**options),
                "list_databases": lambda: client.list_databases(**options),
                "create_container": lambda: database.create_container("new", PartitionKey("/pk"), **options),
                "delete_database": lambda: client.delete_database("db", **options),
            }

            async def check(state):
                for name, call in operations.items():
                    sent = len(server.requests)
                    try:
                        await run(call())
                    except CosmosClientTimeoutError:
                        pass
                    else:
                        pytest.fail(f"{name} did not time out on a {state} client")
                    assert len(server.requests) == sent, f"{name} sent a request on a {state} client"

            await check("new")
            # A longer timeout on a call still works, and connects the client.
            created = container.create_item(ORDER, timeout=10)
            if surface == "async":
                await created
            assert server.requests
            await check("connected")
