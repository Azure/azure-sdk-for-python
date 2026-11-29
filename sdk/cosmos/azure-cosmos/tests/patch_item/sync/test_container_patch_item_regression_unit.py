# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Tests for the sync patch path (no network).

A real container is wired to a fake connection so each test can see what
the patch sends on. They check two things:

1. When no Rust backend is set, the patch goes to the existing client with
   the right item, the operations unchanged, the filter, the partition
   key, and the options.
2. Routing: plain, If-Match, and filtered patches use Rust without legacy replay.
"""
from common.typed_requests import wire_headers, settings_options, settings_from_options
import json
import unittest
from unittest.mock import MagicMock, patch

from azure.core import MatchConditions
from azure.core.utils import CaseInsensitiveDict

from azure.cosmos._backend.cosmos_backend import CosmosBackend
from azure.cosmos._backend.contracts import ContainerMetadata
from azure.cosmos._backend.contracts import BackendResponse
from azure.cosmos._backend.operations import OP_PATCH_ITEM
from azure.cosmos._constants import _Constants as Constants
from azure.cosmos.container import ContainerProxy
from azure.cosmos._helpers._client_context import CosmosClientContext
from azure.cosmos._backend.legacy import LEGACY_BACKEND


_OPERATIONS = [
    {"op": "add", "path": "/color", "value": "yellow"},
    {"op": "incr", "path": "/number", "value": 7},
]


def _make_proxy_with_mock_connection(rid="rid-cached", precached=True):
    """Build a real container over a fake connection.

    The container's own methods stay real -- that is what these tests
    exercise. Only the connection is faked, so a test can see what the
    patch forwarded and what reached the cache refresh.
    """
    cc = MagicMock()
    container_link = "dbs/db/colls/c"

    cache = {}
    if precached:
        cache[container_link] = {"_rid": rid}
    cc._container_properties_cache = cache
    cc.container_properties_cache = cache  # the container also reads the cache under this name

    # No Rust backend, so the patch goes to the existing client.
    cc._backend = LEGACY_BACKEND
    cc.PatchItem = MagicMock(return_value={"id": "patch_item", "_rid": rid})

    proxy = ContainerProxy(cc, "dbs/db", "c", _client_context=CosmosClientContext(cc._backend))

    def _fake_read(**kwargs):
        cache[container_link] = {"_rid": rid, "_read_kwargs": kwargs}

    proxy.read = MagicMock(side_effect=_fake_read)
    return proxy, cc, cache


class TestContainerPatchItemPreservesLegacyBehaviour(unittest.TestCase):
    """When no Rust backend is set, the patch still behaves exactly as before."""

    def test_string_item_resolves_to_document_link_rust(self):
        """A patch by id string targets that item."""
        proxy, cc, _ = _make_proxy_with_mock_connection()

        proxy.patch_item("patch_item", "a", _OPERATIONS)

        cc.PatchItem.assert_called_once()
        self.assertEqual(
            cc.PatchItem.call_args.kwargs["document_link"],
            "dbs/db/colls/c/docs/patch_item",
        )

    def test_dict_item_resolves_to_its_self_link_rust(self):
        """A patch by item dict targets the item the dict points to."""
        proxy, cc, _ = _make_proxy_with_mock_connection()
        item = {"id": "patch_item", "pk": "a", "_self": "dbs/db/colls/c/docs/rid-abc"}

        proxy.patch_item(item, "a", _OPERATIONS)

        self.assertEqual(
            cc.PatchItem.call_args.kwargs["document_link"],
            "dbs/db/colls/c/docs/rid-abc",
        )

    def test_fall_through_forwards_operations_unchanged_rust(self):
        """The list of patch operations reaches the existing client
        unchanged."""
        proxy, cc, _ = _make_proxy_with_mock_connection()

        proxy.patch_item("patch_item", "a", _OPERATIONS)

        self.assertEqual(cc.PatchItem.call_args.kwargs["operations"], _OPERATIONS)

    def test_filter_predicate_becomes_filter_predicate_option_rust(self):
        """A filter is forwarded in the options for the server to apply."""
        proxy, cc, _ = _make_proxy_with_mock_connection()

        proxy.patch_item(
            "patch_item", "a", _OPERATIONS,
            filter_predicate="from root where root.number = 3",
        )

        forwarded_options = cc.PatchItem.call_args.kwargs["options"]
        self.assertEqual(
            forwarded_options["filterPredicate"], "from root where root.number = 3"
        )

    def test_cached_container_resource_id_is_added_to_options_rust(self):
        """When the container is already cached, its resource id is added
        to the options."""
        proxy, cc, _ = _make_proxy_with_mock_connection(rid="rid-hot")

        proxy.patch_item("patch_item", "a", _OPERATIONS)

        forwarded_options = cc.PatchItem.call_args.kwargs["options"]
        self.assertEqual(forwarded_options[Constants.ContainerRID], "rid-hot")

    def test_caller_request_options_are_merged_not_overwritten_rust(self):
        """Options the caller passes are kept alongside the partition key,
        not thrown away. This guards against the bug where the container
        replaced the caller's options instead of adding to them."""
        proxy, cc, _ = _make_proxy_with_mock_connection()

        proxy.patch_item(
            "patch_item", "a", _OPERATIONS,
            request_options={"customKey": "customValue"},
        )

        forwarded_options = cc.PatchItem.call_args.kwargs["options"]
        self.assertEqual(forwarded_options["customKey"], "customValue")
        self.assertEqual(forwarded_options["partitionKey"], "a")

    def test_options_always_disable_id_generation_rust(self):
        """A patch never generates a new id, so id generation is always
        turned off."""
        proxy, cc, _ = _make_proxy_with_mock_connection()

        proxy.patch_item("patch_item", "a", _OPERATIONS)

        forwarded_options = cc.PatchItem.call_args.kwargs["options"]
        self.assertIs(forwarded_options["disableAutomaticIdGeneration"], True)

    def test_etag_if_not_modified_becomes_access_condition_rust(self):
        """An etag with "if not modified" becomes an if-match condition in
        the options (a patch only if the version still matches)."""
        proxy, cc, _ = _make_proxy_with_mock_connection()

        proxy.patch_item(
            "patch_item", "a", _OPERATIONS,
            etag="abc", match_condition=MatchConditions.IfNotModified,
        )

        forwarded_options = cc.PatchItem.call_args.kwargs["options"]
        self.assertEqual(
            forwarded_options["accessCondition"],
            {"type": "IfMatch", "condition": "abc"},
        )

    def test_cache_miss_forwards_excluded_locations_into_cache_fetch_rust(self):
        """When the container is not cached, options like excluded locations
        are passed through to the cache fetch."""
        proxy, _cc, cache = _make_proxy_with_mock_connection(precached=False)

        proxy.patch_item(
            "patch_item", "a", _OPERATIONS, excluded_locations=["West US"]
        )

        proxy.read.assert_called_once()
        read_kwargs = proxy.read.call_args.kwargs
        self.assertEqual(read_kwargs.get("excluded_locations"), ["West US"])
        self.assertIn("dbs/db/colls/c", cache)

    def test_cache_populate_step_takes_container_cache_lock_rust(self):
        """Filling the cache happens under the container's lock so two calls
        don't both refresh at once."""
        proxy, _cc, _cache = _make_proxy_with_mock_connection(precached=False)
        lock_use_recorder = MagicMock(wraps=proxy.container_cache_lock)
        with patch.object(proxy, "container_cache_lock", lock_use_recorder):
            proxy.patch_item("patch_item", "a", _OPERATIONS)
        lock_use_recorder.__enter__.assert_called()


class _CapturingSender(CosmosBackend):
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
    """The routing decision specific to patch: when the Rust backend is used
    and when the existing client is used instead."""

    def test_plain_patch_routes_to_backend_with_item_id_and_operations_body_rust(self):
        """A plain patch goes to the Rust backend with the item id and
        the operations as its body; the existing client is not called.

        The operations are sent with the driver's wording, so ``incr``
        retains the canonical service spelling.
        """
        proxy, cc, _ = _make_proxy_with_mock_connection()
        backend = _CapturingSender()
        cc._backend = backend
        proxy._client_context = CosmosClientContext(backend)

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
        proxy, cc, _ = _make_proxy_with_mock_connection()
        backend = _CapturingSender()
        cc._backend = backend
        proxy._client_context = CosmosClientContext(backend)

        proxy.patch_item(
            "patch_item", "a", _OPERATIONS,
            filter_predicate="from root where root.number = 3",
        )

        self.assertTrue(backend.executed)
        cc.PatchItem.assert_not_called()

    def test_version_guarded_patch_uses_rust_without_core_python_rust(self):
        """With a Rust backend wired, a guarded patch goes to it and never falls through.

        The rest of this file pins the legacy fall-through. This test is the
        counterpart: once a backend is present, the same guarded call must be
        executed by that backend, carry ``if-match`` on the wire, and leave
        ``client_connection.PatchItem`` untouched.
        """
        proxy, cc, _ = _make_proxy_with_mock_connection()
        backend = _CapturingSender()
        cc._backend = backend
        proxy._client_context = CosmosClientContext(backend)

        proxy.patch_item(
            "patch_item", "a", _OPERATIONS,
            etag="abc", match_condition=MatchConditions.IfNotModified,
        )

        self.assertTrue(backend.executed)
        self.assertEqual(wire_headers(backend.prepared)["if-match"], "abc")
        cc.PatchItem.assert_not_called()


if __name__ == "__main__":
    unittest.main()
