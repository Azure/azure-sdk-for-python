# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Unit tests for ``AsyncItemHelper.replace_item`` (no network).

The request shape is covered by the sync tests in ``tests/replace_item/sync/``.
This file checks that the async helper turns the Rust backend's reply into a
``CosmosDict``.
"""
import asyncio
import unittest

from azure.core.utils import CaseInsensitiveDict

from azure.cosmos._backend.contracts import ContainerMetadata
from azure.cosmos._backend.contracts import BackendResponse
from azure.cosmos.aio._backend.cosmos_adapter import AsyncCosmosAdapter
from azure.cosmos.aio._helpers._item_operations import AsyncItemHelper


def _async_backend(response):
    """A fake async Rust backend whose ``execute`` returns ``response``.

    Inheriting from ``AsyncCosmosAdapter`` keeps the real default ``run_operation``."""

    class _CapturingAsyncSender(AsyncCosmosAdapter):
        name = "rust"

        async def get_container_metadata(self, link):
            return ContainerMetadata("rid-cached")

        async def execute(self, prepared, *, deadline=None):
            return response

    return _CapturingAsyncSender()


class TestAsyncReplaceItem(unittest.TestCase):
    """The async replace returns the Rust backend's reply."""

    def test_async_backend_reply_is_parsed_into_cosmos_dict_rust(self):
        """The helper parses the ``BackendResponse`` into a ``CosmosDict``."""
        response = BackendResponse(
            status_code=200,
            sub_status=0,
            headers=CaseInsensitiveDict({"etag": "v2"}),
            body=b'{"id":"order-42","total":129.0}',
        )

        async def _run():
            return await AsyncItemHelper(_async_backend(response)).replace_item(
                container_link="dbs/db/colls/c",
                item_id="order-42",
                body={"id": "order-42", "pk": "customerA", "total": 129.0},
            )

        result = asyncio.run(_run())
        self.assertEqual(result["id"], "order-42")
        self.assertEqual(result.get_response_headers()["etag"], "v2")


if __name__ == "__main__":
    unittest.main()
