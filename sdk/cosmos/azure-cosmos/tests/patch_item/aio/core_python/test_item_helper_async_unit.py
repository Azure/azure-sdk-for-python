# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Legacy-only comparison tests for patch_item."""

import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock
from azure.cosmos._constants import _Constants as Constants
from azure.cosmos.aio._helpers._legacy_item_operations import AsyncLegacyItemHelper


_OPERATIONS = [
    {"op": "add", "path": "/color", "value": "yellow"},
    {"op": "incr", "path": "/number", "value": 7},
]


def _connection_with_cache(rid="rid"):
    """Provide cached routing data for async patch tests."""
    cc = MagicMock()
    cc._container_properties_cache = {"dbs/db/colls/c": {"_rid": rid}}
    cc.PatchItem = AsyncMock(return_value="async-patch-result")
    return cc


class TestAsyncPatchItem(unittest.TestCase):
    def test_async_dispatch_falls_through_to_patch_item(self):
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

    def test_async_cache_miss_awaits_refresh_and_adds_container_resource_id(self):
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
