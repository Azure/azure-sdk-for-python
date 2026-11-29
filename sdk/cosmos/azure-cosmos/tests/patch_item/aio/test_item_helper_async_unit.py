# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""In-process unit tests for ``AsyncItemHelper.patch_item`` -- no network.

``AsyncItemHelper`` shares the option-build, request-prep, and merge helpers
with the sync ``ItemHelper``, so the wire shape is already pinned by the sync
tests in ``tests/patch_item/sync/``. This file covers the async-specific
points:

1. ``PatchItem`` is awaited through the explicit ``AsyncLegacyBackend``, with the resolved
   ``document_link``, the operations forwarded unchanged, and id generation
   disabled.
2. A wired backend's ``BackendResponse`` is parsed into a ``CosmosDict`` and
   ``PatchItem`` is not awaited.
3. Caller If-Match and filter conditions use Rust without replay
   through legacy ``PatchItem``.

The partition key arrives as ``request_options={"partitionKey": ...}`` in
kwargs, the way the container method seeds it.
"""
import asyncio
import json
import unittest
from unittest.mock import AsyncMock, MagicMock

from azure.core import MatchConditions
from azure.core.utils import CaseInsensitiveDict

from azure.cosmos._backend.contracts import ContainerMetadata
from azure.cosmos._backend.contracts import BackendResponse
from azure.cosmos._constants import _Constants as Constants
from azure.cosmos.aio._backend.cosmos_backend import AsyncCosmosBackend
from azure.cosmos.aio._backend.legacy import ASYNC_LEGACY_BACKEND
from azure.cosmos.aio._helpers._item_operations import AsyncItemHelper
from azure.cosmos.aio._helpers._legacy_item_operations import AsyncLegacyItemHelper


_OPERATIONS = [
    {"op": "add", "path": "/color", "value": "yellow"},
    {"op": "incr", "path": "/number", "value": 7},
]


class _CapturingAsyncSender(AsyncCosmosBackend):
    """A real ``AsyncCosmosBackend`` whose ``execute`` is a spy: it records
    calls (so ``.execute_mock.assert_not_awaited()`` still works) and returns
    ``response``. Inheriting from ``AsyncCosmosBackend`` gives
    ``run_operation`` its genuine default implementation, so ``rust_eligible``
    is honoured exactly as it is for the real Rust backend."""

    name = "rust"

    def __init__(self, response):
        self.execute_mock = AsyncMock(return_value=response)

    async def get_container_metadata(self, link):
        return ContainerMetadata("rid-cached")

    async def execute(self, prepared, *, deadline=None):
        return await self.execute_mock(prepared)


def _async_dispatch_backend(response):
    """A real ``AsyncCosmosBackend`` whose ``execute`` returns ``response``
    (the Rust dispatch path -- the helper parses it instead of falling
    through to ``PatchItem``)."""
    return _CapturingAsyncSender(response)


def _connection_with_cache(rid="rid"):
    """Provide cached routing data for async patch tests."""
    cc = MagicMock()
    cc._container_properties_cache = {"dbs/db/colls/c": {"_rid": rid}}
    cc.PatchItem = AsyncMock(return_value="async-patch-result")
    return cc


class TestAsyncPatchItem(unittest.TestCase):
    """The core-python and Rust-dispatch paths for async patch."""

    def test_async_dispatch_falls_through_to_patch_item_rust(self):
        """The explicit core-Python backend awaits ``PatchItem`` and returns
        its value; the resolved ``document_link`` and the ``operations`` are
        forwarded unchanged and id generation is disabled (a patch never
        generates an id)."""
        cc = _connection_with_cache()

        async def _run():
            return await AsyncLegacyItemHelper(cc).patch_item(
                container_link="dbs/db/colls/c",
                document_link="dbs/db/colls/c/docs/patch_item",
                item_id="patch_item",
                patch_operations=_OPERATIONS,
                request_options={"partitionKey": "a"},
            )

        result = asyncio.run(_run())
        self.assertEqual(result, "async-patch-result")
        cc.PatchItem.assert_awaited_once()
        call = cc.PatchItem.call_args
        self.assertEqual(call.kwargs["document_link"], "dbs/db/colls/c/docs/patch_item")
        self.assertEqual(call.kwargs["operations"], _OPERATIONS)
        self.assertIs(call.kwargs["options"]["disableAutomaticIdGeneration"], True)

    def test_async_backend_dispatch_parses_response_and_skips_core_python_rust(self):
        """When the backend returns a ``BackendResponse`` (Rust path), the
        helper parses it into a ``CosmosDict`` and never awaits the legacy
        ``PatchItem``."""
        cc = _connection_with_cache()
        response = BackendResponse(
            status_code=200,
            sub_status=0,
            headers=CaseInsensitiveDict({"etag": "v2"}),
            body=b'{"id":"patch_item","number":10}',
        )

        async def _run():
            return await AsyncItemHelper(_async_dispatch_backend(response)).patch_item(
                container_link="dbs/db/colls/c",
                document_link="dbs/db/colls/c/docs/patch_item",
                item_id="patch_item",
                patch_operations=_OPERATIONS,
                request_options={"partitionKey": "a"},
            )

        result = asyncio.run(_run())
        self.assertEqual(result["id"], "patch_item")
        self.assertEqual(result.get_response_headers()["etag"], "v2")
        cc.PatchItem.assert_not_awaited()

    def test_async_filter_predicate_uses_rust_without_core_python_rust(self):
        """The body retains the condition without invoking legacy."""
        cc = _connection_with_cache()
        backend = _async_dispatch_backend(
            BackendResponse(status_code=200, sub_status=0, headers=None, body=b"{}")
        )

        async def _run():
            await AsyncItemHelper(backend).patch_item(
                container_link="dbs/db/colls/c",
                document_link="dbs/db/colls/c/docs/patch_item",
                item_id="patch_item",
                patch_operations=_OPERATIONS,
                filter_predicate="from root where root.number = 3",
                request_options={"partitionKey": "a"},
            )

        asyncio.run(_run())
        backend.execute_mock.assert_awaited_once()
        prepared = backend.execute_mock.await_args.args[0]
        self.assertEqual(json.loads(prepared.body_bytes)["condition"], "from root where root.number = 3")
        cc.PatchItem.assert_not_awaited()

    def test_async_version_guard_uses_rust_without_core_python_rust(self):
        """A guarded async patch travels as a typed setting, not a raw header, and skips the legacy call.

        ``etag`` plus ``IfNotModified`` reaches the backend as
        ``settings.item.if_match``. It must *not* also appear in the raw
        header map: the binding renders the header itself, so setting both
        would risk sending it twice or disagreeing with itself.

        The legacy ``PatchItem`` must never be awaited on this path.
        """
        cc = _connection_with_cache()
        backend = _async_dispatch_backend(
            BackendResponse(status_code=200, sub_status=0, headers=None, body=b"{}")
        )

        async def _run():
            await AsyncItemHelper(backend).patch_item(
                container_link="dbs/db/colls/c",
                document_link="dbs/db/colls/c/docs/patch_item",
                item_id="patch_item",
                patch_operations=_OPERATIONS,
                etag="abc",
                match_condition=MatchConditions.IfNotModified,
                request_options={"partitionKey": "a"},
            )

        asyncio.run(_run())
        backend.execute_mock.assert_awaited_once()
        prepared = backend.execute_mock.call_args.args[0]
        self.assertEqual(prepared.settings.item.if_match, "abc")
        self.assertNotIn("if-match", prepared.headers)
        cc.PatchItem.assert_not_awaited()

    def test_async_cache_miss_awaits_refresh_and_adds_container_resource_id_rust(self):
        """Async cache miss: ``_refresh_container_properties_cache`` is
        awaited and the refreshed rid is written into the options."""
        cc = MagicMock()
        cache = {}

        async def refresh(link):
            cache[link] = {"_rid": "rid-after-async-refresh"}

        cc._container_properties_cache = cache
        cc._refresh_container_properties_cache = AsyncMock(side_effect=refresh)
        cc.PatchItem = AsyncMock(return_value="ok")

        async def _run():
            await AsyncLegacyItemHelper(cc).patch_item(
                container_link="dbs/db/colls/c",
                document_link="dbs/db/colls/c/docs/x",
                item_id="x",
                patch_operations=_OPERATIONS,
                request_options={"partitionKey": "a"},
            )

        asyncio.run(_run())
        cc._refresh_container_properties_cache.assert_awaited_once_with("dbs/db/colls/c")
        options = cc.PatchItem.call_args.kwargs["options"]
        self.assertEqual(options[Constants.ContainerRID], "rid-after-async-refresh")


if __name__ == "__main__":
    unittest.main()
