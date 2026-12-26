# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Real management proxies with scripted responses at the native request boundary."""

import asyncio
from concurrent.futures import Future
import inspect
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from azure.cosmos import CosmosClient
from azure.cosmos._backend.item_client import ItemOperationClient
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient


DATABASE = {"id": "sales", "_rid": "db", "_self": "dbs/db/"}
CONTAINER = {
    "id": "orders", "_rid": "coll", "_self": "dbs/db/colls/coll/",
    "partitionKey": {"paths": ["/pk"], "kind": "Hash", "version": 2},
}
OFFER = {"id": "offer", "_rid": "offer", "_self": "offers/offer/", "content": {"offerThroughput": 800}}


class ResourceCase:
    def __init__(self, asynchronous, **client_options):
        self.asynchronous = asynchronous
        self.requests = []
        self.replies = []
        self.backend = ItemOperationClient(client_options)
        extension = SimpleNamespace(
            _DriverTransportError=type("DriverTransportError", (Exception,), {}),
            _DriverResponseError=type("DriverResponseError", (Exception,), {}),
        )
        for op in (
            "read_database", "create_database", "delete_database", "create_container", "read_container",
            "replace_container", "delete_container", "list_databases", "query_databases", "list_containers",
            "query_containers", "get_throughput", "replace_throughput", "read_offer",
        ):
            setattr(extension, op, Mock(side_effect=self._dispatch))
            setattr(extension, op + "_async", AsyncMock(side_effect=self._dispatch))
        future = Future()
        future.set_result(object())
        self.backend._acquire = Mock(return_value=(extension, future))
        cache = {}
        self.connection = SimpleNamespace(
            url_connection="https://account.documents.azure.com/",
            item_client=self.backend, default_headers={}, last_response_headers={},
            _container_properties_cache=cache, _set_container_properties_cache=cache.__setitem__,
        )
        cls = AsyncCosmosClient if asynchronous else CosmosClient
        self.client = cls.__new__(cls)
        self.client.client_connection = self.connection
        self.database = self.client.get_database_client(DATABASE["id"])
        self.container = self.database.get_container_client(CONTAINER["id"])

    def reply(self, body=None, *, status=200, headers=None, substatus=0):
        self.replies.append((status, substatus, {"etag": '"v1"', **(headers or {})},
                             b"" if body is None else json.dumps(body).encode(), (1, "summary")))

    def _dispatch(self, handle, prepared, *, timeout_seconds=None):
        self.requests.append((prepared, timeout_seconds))
        assert self.replies, f"Unexpected {prepared.op} call"
        return self.replies.pop(0)

    @property
    def operations(self):
        return [prepared.op for prepared, _ in self.requests]

    @staticmethod
    def call(result):
        return asyncio.run(result) if inspect.isawaitable(result) else result

    def page(self, pages):
        async def next_page():
            return [row async for row in await pages.__anext__()]
        return asyncio.run(next_page()) if self.asynchronous else list(next(pages))
