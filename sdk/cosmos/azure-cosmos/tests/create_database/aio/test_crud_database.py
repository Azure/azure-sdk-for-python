# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Check that the async client can set, read and change a database's throughput."""
import unittest
import uuid

import pytest

from config.clients import create_setup_client_async


@pytest.mark.cosmosLong
class TestCRUDDatabaseOperationsAsync(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        self.key_client = create_setup_client_async()
        self.addAsyncCleanup(self.key_client.close)
        await self.key_client.__aenter__()

    async def test_database_level_offer_throughput_async(self):
        """Throughput set at the database level can be read back and then changed.

        Creates a database with 1000 request units, confirms ``get_throughput``
        reports that figure, then raises it to 2000 through
        ``begin_replace_throughput`` and confirms the new value comes back.

        The replace must return the new value, not the value the database was created with.
        """
        offer_throughput = 1000
        database_id = str(uuid.uuid4())
        created_db = await self.key_client.create_database(
            id=database_id,
            offer_throughput=offer_throughput
        )
        self.addAsyncCleanup(self.key_client.delete_database, database_id)
        assert created_db.id == database_id

        offer = await created_db.get_throughput()
        assert offer.offer_throughput == offer_throughput

        new_offer_throughput = 2000
        poller = await created_db.begin_replace_throughput(new_offer_throughput)
        offer = await poller.result()
        assert offer.offer_throughput == new_offer_throughput
