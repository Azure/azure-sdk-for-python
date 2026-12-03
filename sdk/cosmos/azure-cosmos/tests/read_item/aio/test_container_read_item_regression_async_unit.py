# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Tests for the async read path (no network).

The async version of the sync read tests. They check that the Rust backend
handles the read and the old client on the connection is not called.
"""
import unittest
from unittest.mock import AsyncMock, MagicMock

from azure.core.utils import CaseInsensitiveDict

from azure.cosmos._backend.contracts import ContainerMetadata
from azure.cosmos._backend.contracts import BackendResponse
from azure.cosmos._backend.operations import OP_READ_ITEM
from azure.cosmos.aio._backend.cosmos_backend import AsyncCosmosBackend
from azure.cosmos.aio._container import ContainerProxy
from azure.cosmos._helpers._client_context import CosmosClientContext


class _CapturingAsyncSender(AsyncCosmosBackend):
    """A fake async backend that records the request it was given."""

    name = "rust"

    def __init__(self):
        self.executed = False
        self.prepared = None

    async def get_container_metadata(self, link):
        return ContainerMetadata("rid-cached")

    async def execute(self, prepared, *, deadline=None):
        self.executed = True
        self.prepared = prepared
        return BackendResponse(
            status_code=200,
            sub_status=0,
            headers=CaseInsensitiveDict({"etag": "v1"}),
            body=b'{"id":"read_item","number":5}',
        )


class TestAsyncContainerReadItemRouting(unittest.IsolatedAsyncioTestCase):
    """The async read goes to the Rust backend, like the sync read."""

    async def test_read_routes_to_backend_with_item_id_rust(self):
        """A read goes to the Rust backend with the item id; the existing
        client is not called."""
        cc = MagicMock()
        cc.ReadItem = AsyncMock()
        backend = _CapturingAsyncSender()
        cc._backend = backend
        proxy = ContainerProxy(cc, "dbs/db", "c", _client_context=CosmosClientContext(backend))

        result = await proxy.read_item("read_item", "a")

        self.assertTrue(backend.executed)
        cc.ReadItem.assert_not_awaited()
        self.assertEqual(backend.prepared.op, OP_READ_ITEM)
        self.assertEqual(backend.prepared.item_id, "read_item")
        self.assertEqual(result["id"], "read_item")


if __name__ == "__main__":
    unittest.main()
