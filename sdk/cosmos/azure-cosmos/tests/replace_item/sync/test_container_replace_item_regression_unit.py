# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Unit tests for ``ContainerProxy.replace_item`` (no network).

A real container is wired to a fake connection and a fake Rust backend. They
check which item the replace targets and that the old client on the
connection is not called.
"""
import json
import unittest
from unittest.mock import MagicMock

from azure.core.utils import CaseInsensitiveDict

from azure.cosmos._backend.cosmos_backend import CosmosBackend
from azure.cosmos._backend.contracts import ContainerMetadata
from azure.cosmos._backend.contracts import BackendResponse
from azure.cosmos.container import ContainerProxy
from azure.cosmos._helpers._client_context import CosmosClientContext


class _CapturingSender(CosmosBackend):
    """A fake backend that records the request it was given."""

    name = "rust"

    def __init__(self):
        self.prepared = None

    def get_container_metadata(self, link):
        return ContainerMetadata("rid-cached")

    def execute(self, prepared, *, deadline=None):
        self.prepared = prepared
        return BackendResponse(
            status_code=200,
            sub_status=0,
            headers=CaseInsensitiveDict({"etag": "v2"}),
            body=b'{"id":"A","pk":"a"}',
        )


class TestContainerReplaceItemTarget(unittest.TestCase):
    """The replace targets the ``item`` argument, not the id in the body."""

    def test_backend_path_uses_item_id_from_item_not_body_rust(self):
        """A replacement targets the supplied string ID or dictionary's _self link, not the body's ID."""
        cc = MagicMock()
        backend = _CapturingSender()
        cc._backend = backend
        proxy = ContainerProxy(cc, "dbs/db", "c", _client_context=CosmosClientContext(backend))

        proxy.replace_item("A", {"id": "A", "pk": "a"})
        self.assertEqual(backend.prepared.item_id, "A")
        cc.ReplaceItem.assert_not_called()

        item = {"id": "A", "pk": "a", "_self": "dbs/db/colls/c/docs/rid-A"}
        proxy.replace_item(item, {"id": "B", "pk": "a"})
        self.assertIsNone(backend.prepared.item_id)
        self.assertEqual(backend.prepared.item_self_link, item["_self"])
        self.assertEqual(json.loads(backend.prepared.body_bytes)["id"], "B")
        cc.ReplaceItem.assert_not_called()


if __name__ == "__main__":
    unittest.main()
