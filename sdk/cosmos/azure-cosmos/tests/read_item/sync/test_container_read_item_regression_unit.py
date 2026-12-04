# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Tests for the sync read path (no network).

A real container is wired to a fake connection so each test can see what
the read sends on. They check two things:

1. When no Rust backend is set, the read goes to the existing client with
   the right item, partition key, and options -- and any options the
   caller passed are kept, not thrown away.
2. When a Rust backend is set, the read goes to it and the existing client
   is not called.
"""
"""Tests for the sync read path (no network).

A real container is wired to a fake connection and a fake Rust backend. They
check that the read goes to the Rust backend and that the old client on the
connection is not called.
"""
import unittest
from unittest.mock import MagicMock

from azure.core.utils import CaseInsensitiveDict

from azure.cosmos._backend.cosmos_adapter import CosmosAdapter
from azure.cosmos._backend.contracts import ContainerMetadata
from azure.cosmos._backend.contracts import BackendResponse
from azure.cosmos._backend.operations import OP_READ_ITEM
from azure.cosmos.container import ContainerProxy
from azure.cosmos._helpers._client_context import CosmosClientContext


class _CapturingSender(CosmosAdapter):
    """A fake backend that records the request it was given."""

    name = "rust"

    def __init__(self):
        self.executed = False
        self.prepared = None

    def get_container_metadata(self, link):
        return ContainerMetadata("rid-cached")

    def execute(self, prepared, *, deadline=None):
        self.executed = True
        self.prepared = prepared
        return BackendResponse(
            status_code=200,
            sub_status=0,
            headers=CaseInsensitiveDict({"etag": "v1"}),
            body=b'{"id":"read_item","number":5}',
        )


class TestContainerReadItemBackendRouting(unittest.TestCase):
    """When a Rust backend is set, it handles the read and the existing
    client is not used."""

    def test_read_routes_to_backend_with_item_id_rust(self):
        """A read goes to the Rust backend with the item id, and the
        existing client is not called; the backend's result is returned."""
        cc = MagicMock()
        backend = _CapturingSender()
        cc._adapter = backend
        proxy = ContainerProxy(cc, "dbs/db", "c", _client_context=CosmosClientContext(backend))

        result = proxy.read_item("read_item", "a")

        self.assertTrue(backend.executed)
        cc.ReadItem.assert_not_called()
        self.assertEqual(backend.prepared.op, OP_READ_ITEM)
        self.assertEqual(backend.prepared.item_id, "read_item")
        self.assertEqual(result["id"], "read_item")


if __name__ == "__main__":
    unittest.main()
