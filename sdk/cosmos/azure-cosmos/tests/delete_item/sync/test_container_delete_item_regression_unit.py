# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Tests for the sync delete path (no network).

A real container is wired to a fake connection and a fake Rust backend. They
check that the delete goes to the Rust backend with the right target, and
that the old client on the connection is not called.
"""
import unittest
from unittest.mock import MagicMock

import pytest
from azure.core.utils import CaseInsensitiveDict

from azure.cosmos._backend.cosmos_adapter import CosmosAdapter
from azure.cosmos._backend.contracts import ContainerMetadata
from azure.cosmos._backend.contracts import BackendResponse
from azure.cosmos._backend.operations import OP_DELETE_ITEM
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
            status_code=204,
            sub_status=0,
            headers=CaseInsensitiveDict({"etag": "v1"}),
            body=b"",
        )


def _make_proxy():
    """Build a real container over a fake connection and a fake Rust backend."""
    cc = MagicMock()
    backend = _CapturingSender()
    cc._adapter = backend
    proxy = ContainerProxy(cc, "dbs/db", "c", _client_context=CosmosClientContext(backend))
    return proxy, cc, backend


def test_delete_rejects_old_positional_metrics_argument_rust():
    """delete_item takes only the item and partition key by position. An old
    third positional argument is refused by the method signature, and nothing
    is sent.
    """
    container, connection, backend = _make_proxy()
    with pytest.raises(TypeError, match=r"delete_item\(\) takes 3 positional arguments but 4 were given"):
        container.delete_item("order", "customer", False)
    assert not backend.executed
    connection.DeleteItem.assert_not_called()


class TestContainerDeleteItemBackendRouting(unittest.TestCase):
    """The Rust backend handles the delete and the old client is not used."""

    def test_mapping_preserves_self_link_even_without_item_id_rust(self):
        for include_id in (False, True):
            with self.subTest(include_id=include_id):
                proxy, cc, backend = _make_proxy()
                target = {"_self": "dbs/old-db/colls/old-container/docs/old-item/"}
                if include_id:
                    target["id"] = "same-id"
                self.assertIsNone(proxy.delete_item(target, "a"))
                self.assertEqual(backend.prepared.item_self_link, target["_self"])
                self.assertIsNone(backend.prepared.item_id)
                cc.DeleteItem.assert_not_called()

    def test_mapping_without_self_link_does_not_fall_back_to_id_rust(self):
        proxy, cc, backend = _make_proxy()
        with self.assertRaises(KeyError):
            proxy.delete_item({"id": "same-id"}, "a")
        self.assertFalse(backend.executed)
        cc.DeleteItem.assert_not_called()

    def test_non_string_self_link_fails_before_sending_rust(self):
        proxy, _, backend = _make_proxy()
        with self.assertRaisesRegex(TypeError, "target _self must be a string"):
            proxy.delete_item({"id": "same-id", "_self": None}, "a")
        self.assertFalse(backend.executed)

    def test_delete_routes_to_backend_with_item_id_rust(self):
        """A delete goes to the Rust backend with the item id; the
        existing client is not called and the call returns nothing."""
        proxy, cc, backend = _make_proxy()

        result = proxy.delete_item("delete_item", "a")

        self.assertTrue(backend.executed)
        cc.DeleteItem.assert_not_called()
        self.assertEqual(backend.prepared.op, OP_DELETE_ITEM)
        self.assertEqual(backend.prepared.item_id, "delete_item")
        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()
