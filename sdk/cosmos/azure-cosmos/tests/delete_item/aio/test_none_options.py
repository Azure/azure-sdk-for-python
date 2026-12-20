# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Async ``test_delete_item_none_options_async`` test.

Self-contained: builds its own database + container through a key client
in ``asyncSetUp`` and deletes them on cleanup. The tested operations run
on the data client (key or Microsoft Entra ID sign-in).

Run with::

    pytest --noconftest tests/delete_item/aio/test_none_options.py -v
"""
import unittest
import uuid

import pytest

from config.clients import create_data_client_async, create_setup_client_async

from azure.cosmos import PartitionKey
from azure.cosmos.exceptions import CosmosHttpResponseError


@pytest.mark.cosmosEmulator
class TestNoneOptionsAsync(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        # The key client creates the database and container; the data client
        # (key or Microsoft Entra ID sign-in) runs the tested operations.
        self.key_client = create_setup_client_async()
        await self.key_client.__aenter__()
        self.addAsyncCleanup(self.key_client.close)
        self.client = create_data_client_async()
        await self.client.__aenter__()
        self.addAsyncCleanup(self.client.close)
        self._db_id = "delete_item_none_options_" + uuid.uuid4().hex[:8]
        self._container_id = "c_" + uuid.uuid4().hex[:8]
        key_database = await self.key_client.create_database(self._db_id)
        self.addAsyncCleanup(self._delete_owned_database)
        self.key_container = await key_database.create_container(
            id=self._container_id,
            partition_key=PartitionKey(path="/pk"),
        )
        self.database = self.client.get_database_client(self._db_id)
        self.container = self.database.get_container_client(self._container_id)

    async def _delete_owned_database(self):
        try:
            await self.key_client.delete_database(self._db_id)
        except Exception:  # pylint: disable=broad-except
            pass

    async def _create_sample_item(self):
        item = {"id": str(uuid.uuid4()), "pk": "pk-value", "value": 42}
        await self.container.create_item(
            item,
            indexing_directive=None,
            enable_automatic_id_generation=False,
            session_token=None,
            initial_headers=None,
            priority=None,
            no_response=None,
            throughput_bucket=None,
        )
        return item

    async def test_delete_item_none_options_async(self):
        """Verify the async delete_item accepts None for supported optional kwargs and removes the item.

        The kwargs are session_token, initial_headers, etag, match_condition, priority and throughput_bucket.
        """
        item = await self._create_sample_item()
        await self.container.delete_item(
            item["id"],
            partition_key=item["pk"],
            session_token=None,
            initial_headers=None,
            etag=None,
            match_condition=None,
            priority=None,
            throughput_bucket=None,
        )
        with self.assertRaises(CosmosHttpResponseError):
            await self.container.read_item(
                item["id"],
                partition_key=item["pk"],
                session_token=None,
                initial_headers=None,
                max_integrated_cache_staleness_in_ms=None,
                priority=None,
                throughput_bucket=None,
            )
