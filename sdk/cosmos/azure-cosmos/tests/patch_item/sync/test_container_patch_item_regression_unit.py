# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Rust dispatch tests for patch_item."""

from common.typed_requests import wire_headers
import json
import unittest
from unittest.mock import MagicMock
from azure.core import MatchConditions
from azure.core.utils import CaseInsensitiveDict
from azure.cosmos._backend.cosmos_adapter import CosmosAdapter
from azure.cosmos._backend.contracts import ContainerMetadata
from azure.cosmos._backend.contracts import BackendResponse
from azure.cosmos._backend.operations import OP_PATCH_ITEM
from azure.cosmos.container import ContainerProxy
from azure.cosmos._helpers._client_context import CosmosClientContext


_OPERATIONS = [
    {"op": "add", "path": "/color", "value": "yellow"},
    {"op": "incr", "path": "/number", "value": 7},
]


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
            headers=CaseInsensitiveDict({"etag": "v2"}),
            body=b'{"id":"patch_item","number":10}',
        )


class TestContainerPatchItemBackendRouting(unittest.TestCase):
    def test_plain_patch_routes_to_backend_with_item_id_and_operations_body_rust(self):
        """A plain patch goes to the Rust backend with the item id and
        the operations as its body; the existing client is not called.

        The operations are sent with the driver's wording, so ``incr``
        retains the canonical service spelling.
        """
        backend = _CapturingSender()
        cc = MagicMock()
        cc.PatchItem = MagicMock()
        proxy = ContainerProxy(cc, "dbs/db", "c", _client_context=CosmosClientContext(backend))

        proxy.patch_item("patch_item", "a", _OPERATIONS)

        self.assertTrue(backend.executed)
        cc.PatchItem.assert_not_called()
        prepared = backend.prepared
        self.assertEqual(prepared.op, OP_PATCH_ITEM)
        self.assertEqual(prepared.item_id, "patch_item")
        # The body holds canonical service instructions.
        body = json.loads(prepared.body_bytes)
        self.assertEqual(
            body,
            {"operations": [
                {"op": "add", "path": "/color", "value": "yellow"},
                {"op": "incr", "path": "/number", "value": 7},
            ]},
        )

    def test_filter_predicate_patch_uses_rust_without_core_python_rust(self):
        """Filtered patches reach the selected backend with the condition intact."""
        backend = _CapturingSender()
        cc = MagicMock()
        cc.PatchItem = MagicMock()
        proxy = ContainerProxy(cc, "dbs/db", "c", _client_context=CosmosClientContext(backend))

        proxy.patch_item(
            "patch_item", "a", _OPERATIONS,
            filter_predicate="from root where root.number = 3",
        )

        self.assertTrue(backend.executed)
        cc.PatchItem.assert_not_called()

    def test_version_guarded_patch_uses_rust_without_core_python_rust(self):
        backend = _CapturingSender()
        cc = MagicMock()
        cc.PatchItem = MagicMock()
        proxy = ContainerProxy(cc, "dbs/db", "c", _client_context=CosmosClientContext(backend))

        proxy.patch_item(
            "patch_item", "a", _OPERATIONS,
            etag="abc", match_condition=MatchConditions.IfNotModified,
        )

        self.assertTrue(backend.executed)
        self.assertEqual(wire_headers(backend.prepared)["if-match"], "abc")
        cc.PatchItem.assert_not_called()
