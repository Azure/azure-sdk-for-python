# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Tests for the async delete path (no network).

The async version of the sync delete tests. They check that the Rust
backend handles the delete and the old client on the connection is not called.
"""
import unittest
from unittest.mock import AsyncMock, MagicMock

from azure.core.utils import CaseInsensitiveDict

from azure.cosmos._backend.contracts import ContainerMetadata
from azure.cosmos._backend.contracts import BackendResponse
from azure.cosmos._backend.operations import OP_DELETE_ITEM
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
            status_code=204,
            sub_status=0,
            headers=CaseInsensitiveDict({"etag": "v1"}),
            body=b"",
        )


def _make_async_proxy():
    """Build a real async container over a fake connection and a fake Rust backend."""
    cc = MagicMock()
    cc.DeleteItem = AsyncMock()
    backend = _CapturingAsyncSender()
    cc._backend = backend
    proxy = ContainerProxy(cc, "dbs/db", "c", _client_context=CosmosClientContext(backend))
    return proxy, cc, backend


class TestAsyncContainerDeleteItemRouting(unittest.IsolatedAsyncioTestCase):
    """The async delete goes to the Rust backend, like the sync delete."""

    async def test_mapping_preserves_self_link_even_without_item_id_rust(self):
        for include_id in (False, True):
            with self.subTest(include_id=include_id):
                proxy, cc, backend = _make_async_proxy()
                target = {"_self": "dbs/old-db/colls/old-container/docs/old-item/"}
                if include_id:
                    target["id"] = "same-id"
                self.assertIsNone(await proxy.delete_item(target, "a"))
                self.assertEqual(backend.prepared.item_self_link, target["_self"])
                self.assertIsNone(backend.prepared.item_id)
                cc.DeleteItem.assert_not_awaited()

    async def test_mapping_without_self_link_does_not_fall_back_to_id_rust(self):
        proxy, cc, backend = _make_async_proxy()
        with self.assertRaises(KeyError):
            await proxy.delete_item({"id": "same-id"}, "a")
        self.assertFalse(backend.executed)
        cc.DeleteItem.assert_not_awaited()

    async def test_non_string_self_link_fails_before_sending_rust(self):
        proxy, _, backend = _make_async_proxy()
        with self.assertRaisesRegex(TypeError, "target _self must be a string"):
            await proxy.delete_item({"id": "same-id", "_self": None}, "a")
        self.assertFalse(backend.executed)

    async def test_delete_routes_to_backend_with_item_id_rust(self):
        """A delete goes to the Rust backend with the item id; the
        existing client is not called and the call returns nothing."""
        proxy, cc, backend = _make_async_proxy()

        result = await proxy.delete_item("delete_item", "a")

        self.assertTrue(backend.executed)
        cc.DeleteItem.assert_not_awaited()
        self.assertEqual(backend.prepared.op, OP_DELETE_ITEM)
        self.assertEqual(backend.prepared.item_id, "delete_item")
        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()
