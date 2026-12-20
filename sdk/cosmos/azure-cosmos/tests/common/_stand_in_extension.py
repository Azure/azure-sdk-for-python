# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""A stand-in for the compiled extension, for unit tests that must not reach an account.

Install it on a client with ``use_extension``. Every request the client sends is
recorded in ``calls`` and then fails with ``error``.
"""

import asyncio
from concurrent.futures import Future

from azure.cosmos import CosmosClient
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient


class FailingExtension:
    """Records each request it is given and fails it with ``error``."""

    def __init__(self, error=None):
        self.error = error if error is not None else RuntimeError("the stand-in extension refuses every request")
        self.calls = []
        self._DriverResponseError = type("_DriverResponseError", (Exception,), {})
        self._DriverTransportError = type("_DriverTransportError", (Exception,), {})

    def _ItemFeedCursor(self):
        return type("_Cursor", (), {
            "can_retry_setup": lambda _self: True,
            "query_continuation": lambda _self: None,
        })()

    def __getattr__(self, name):
        def send(*_args, **_kwargs):
            self.calls.append(name)
            raise self.error

        async def send_async(*args, **kwargs):
            return send(*args, **kwargs)

        return send_async if name.endswith("_async") else send


def use_extension(client, extension):
    """Make ``client`` send every request to ``extension``."""
    handle = Future()
    handle.set_result("handle")
    client.client_connection.item_client._acquire = lambda *_: (extension, handle)  # pylint: disable=protected-access


# Public operations that send a request, as (object, method, positional arguments).
# The object is "client", "database" or "container".
PUBLIC_OPERATIONS = [
    ("container", "read_item", ("order-42",)),
    ("container", "create_item", ({"id": "order-42", "customerId": "customer-17"},)),
    ("database", "read", ()),
    ("client", "create_database", ("sales",)),
    ("client", "create_database_if_not_exists", ("sales",)),
    ("container", "query_items", ("SELECT * FROM c",)),
    ("container", "query_items_change_feed", ()),
    ("client", "list_databases", ()),
    ("client", "query_databases", ("SELECT * FROM c",)),
    ("database", "list_containers", ()),
    ("database", "query_containers", ("SELECT * FROM c",)),
]


def _targets(client):
    database = client.get_database_client("sales")
    return {"client": client, "database": database, "container": database.get_container_client("orders")}


def call_operation(async_mode, owner, operation, args, kwargs, extension):
    """Call one public operation on a new client that sends to ``extension``.

    Paged results are read to the end, so a request would be sent if the
    operation accepted the arguments.
    """
    endpoint, key = "https://stand-in.invalid", "dGVzdC1rZXk="
    if not async_mode:
        with CosmosClient(endpoint, key) as client:
            use_extension(client, extension)
            result = getattr(_targets(client)[owner], operation)(*args, **kwargs)
            if not isinstance(result, dict):
                list(result)
        return

    async def run():
        async with AsyncCosmosClient(endpoint, key) as client:
            use_extension(client, extension)
            result = getattr(_targets(client)[owner], operation)(*args, **kwargs)
            if hasattr(result, "__aiter__"):
                [_ async for _ in result]
            else:
                await result

    asyncio.run(run())
