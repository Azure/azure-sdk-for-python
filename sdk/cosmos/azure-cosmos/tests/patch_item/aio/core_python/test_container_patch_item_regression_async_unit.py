# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Legacy-only comparison tests for patch_item."""

import unittest
from unittest.mock import AsyncMock, MagicMock
from azure.cosmos.aio._container import ContainerProxy
from azure.cosmos._helpers._client_context import CosmosClientContext
from azure.cosmos.aio._backend.legacy import ASYNC_LEGACY_BACKEND


_OPERATIONS = [
    {"op": "add", "path": "/color", "value": "yellow"},
    {"op": "incr", "path": "/number", "value": 7},
]


def _make_async_proxy(rid="rid-cached"):
    """Build a real async container over a fake connection."""
    cc = MagicMock()
    container_link = "dbs/db/colls/c"

    cache = {container_link: {"_rid": rid}}
    cc._container_properties_cache = cache
    cc.container_properties_cache = cache

    cc._backend = ASYNC_LEGACY_BACKEND
    cc.PatchItem = AsyncMock(return_value={"id": "patch_item", "_rid": rid})

    proxy = ContainerProxy(cc, "dbs/db", "c", _client_context=CosmosClientContext(cc._backend))
    return proxy, cc


class TestAsyncContainerPatchItemRouting(unittest.IsolatedAsyncioTestCase):
    async def test_caller_request_options_are_merged_not_overwritten(self):
        """Options the caller passes are kept alongside the partition key
        (the async half of the merge guard)."""
        proxy, cc = _make_async_proxy()

        await proxy.patch_item(
            "patch_item", "a", _OPERATIONS,
            request_options={"customKey": "customValue"},
        )

        forwarded_options = cc.PatchItem.call_args.kwargs["options"]
        self.assertEqual(forwarded_options["customKey"], "customValue")
        self.assertEqual(forwarded_options["partitionKey"], "a")
