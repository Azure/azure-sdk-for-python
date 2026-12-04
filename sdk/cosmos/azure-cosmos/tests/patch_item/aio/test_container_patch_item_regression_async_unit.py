# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Rust dispatch tests for patch_item."""

import unittest
from unittest.mock import AsyncMock, MagicMock
from azure.core.utils import CaseInsensitiveDict
from azure.cosmos._backend.contracts import ContainerMetadata
from azure.cosmos._backend.contracts import BackendResponse
from azure.cosmos._backend.operations import OP_PATCH_ITEM
from azure.cosmos.aio._backend.cosmos_adapter import AsyncCosmosAdapter
from azure.cosmos.aio._container import ContainerProxy
from azure.cosmos._helpers._client_context import CosmosClientContext


_OPERATIONS = [
    {"op": "add", "path": "/color", "value": "yellow"},
    {"op": "incr", "path": "/number", "value": 7},
]


class _CapturingAsyncSender(AsyncCosmosAdapter):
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
            headers=CaseInsensitiveDict({"etag": "v2"}),
            body=b'{"id":"patch_item","number":10}',
        )


class TestAsyncContainerPatchItemRouting(unittest.IsolatedAsyncioTestCase):
    async def test_plain_patch_routes_to_backend_rust(self):
        """A plain patch goes to the Rust backend; the existing client is
        not called."""
        backend = _CapturingAsyncSender()
        cc = MagicMock()
        cc.PatchItem = AsyncMock()
        proxy = ContainerProxy(cc, "dbs/db", "c", _client_context=CosmosClientContext(backend))

        await proxy.patch_item("patch_item", "a", _OPERATIONS)

        self.assertTrue(backend.executed)
        cc.PatchItem.assert_not_awaited()
        self.assertEqual(backend.prepared.op, OP_PATCH_ITEM)
        self.assertEqual(backend.prepared.item_id, "patch_item")

    async def test_filter_predicate_patch_uses_rust_without_core_python_rust(self):
        """Filtered patches use the selected backend without legacy replay."""
        backend = _CapturingAsyncSender()
        cc = MagicMock()
        cc.PatchItem = AsyncMock()
        proxy = ContainerProxy(cc, "dbs/db", "c", _client_context=CosmosClientContext(backend))

        await proxy.patch_item(
            "patch_item", "a", _OPERATIONS,
            filter_predicate="from root where root.number = 3",
        )

        self.assertTrue(backend.executed)
        cc.PatchItem.assert_not_awaited()
