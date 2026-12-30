# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check that a timeout below one second returns control to the app at about that time."""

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
    result = subprocess.run(
        sdk_python_command(
            "from common.test_short_timeout_wire_unit import _main; _main(*sys.argv[1:])", surface, setting,
        ),
        env={**os.environ, "AZURE_COSMOS_CONNECTION_POOL_IS_HTTP2_ALLOWED": "false"},
        capture_output=True, text=True, timeout=40, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def _main(surface, setting):
    asyncio.run(_time_out_slow_operations(surface, setting))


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
