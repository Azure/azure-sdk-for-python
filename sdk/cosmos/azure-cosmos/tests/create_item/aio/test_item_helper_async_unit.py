# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Offline tests for the async create helper on the old request path (``AsyncLegacyItemHelper``).

No request is sent.
"""
from common.request_preparation import call_create_item_helper
import asyncio
import unittest
from unittest.mock import MagicMock, AsyncMock

from azure.cosmos._constants import _Constants as Constants
from azure.cosmos.aio._helpers._legacy_item_operations import AsyncLegacyItemHelper


class TestAsyncItemHelper(unittest.TestCase):
    """Checks the two steps the async create helper awaits.

    The helper awaits ``CreateItem`` on the connection, and when the container
    is not cached yet, it awaits the cache refresh first.
    """

    def test_async_dispatch_falls_through_to_create_item_rust(self):
        """The helper awaits ``CreateItem`` on the connection and returns its result."""
        cc = MagicMock()
        cc._container_properties_cache = {"dbs/db/colls/c": {"_rid": "rid"}}
        cc._AddPartitionKey = AsyncMock(
            side_effect=lambda _l, _d, opts: dict(opts, partitionKey="stub-pk")
        )
        cc.CreateItem = AsyncMock(return_value="async-result")

        async def _run():
            return await call_create_item_helper(AsyncLegacyItemHelper(cc),
                container_link="dbs/db/colls/c",
                body={"id": "x"},
            )

        result = asyncio.run(_run())
        self.assertEqual(result, "async-result")
        cc.CreateItem.assert_awaited_once()

    def test_async_cache_miss_awaits_refresh_rust(self):
        """When the container is not cached yet, the helper refreshes the
        cache and then uses the freshly fetched resource id."""
        cc = MagicMock()
        cache = {}

        async def refresh(link):
            cache[link] = {"_rid": "rid-after-async-refresh"}

        cc._container_properties_cache = cache
        cc._refresh_container_properties_cache = AsyncMock(side_effect=refresh)
        cc._AddPartitionKey = AsyncMock(
            side_effect=lambda _l, _d, opts: dict(opts, partitionKey="stub-pk")
        )
        cc.CreateItem = AsyncMock(return_value="ok")

        async def _run():
            await call_create_item_helper(AsyncLegacyItemHelper(cc),
                container_link="dbs/db/colls/c",
                body={"id": "x"},
            )

        asyncio.run(_run())
        cc._refresh_container_properties_cache.assert_awaited_once_with("dbs/db/colls/c")
        options = cc.CreateItem.call_args.kwargs["options"]
        self.assertEqual(options[Constants.ContainerRID], "rid-after-async-refresh")


if __name__ == "__main__":
    unittest.main()
