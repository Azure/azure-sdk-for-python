# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Replace-throughput checks (async).

Why this file exists: see the sync sibling
(``replace_throughput/sync/test_crud_container.py``). This is the async
surface of the same contract: a customer who changes throughput through the async
client must get the same applied RU/s back, and the same client-side guard when a
``ThroughputProperties`` mixes fixed and autoscale settings.

Self-contained: builds its own database + container in ``asyncSetUp`` and deletes them in
``asyncTearDown``. The container is created with dedicated throughput because
``begin_replace_throughput`` only has an offer to change when the container owns one.

Run with::

    pytest --noconftest tests/replace_throughput/aio/test_crud_container_async.py -v
"""
import os
import unittest
import uuid

import pytest

from azure.cosmos import PartitionKey, ThroughputProperties
from azure.cosmos.aio import CosmosClient


HOST = os.environ.get("ACCOUNT_HOST", "https://localhost:8081/")
KEY = os.environ.get(
    "ACCOUNT_KEY",
    "C2y6yDjf5/R+ob0N8A7Cgv30VRDJIWEHLM+4QDU5DE2nQ9nDuVTqobD4b8mGGyPMbIZnqyMsEcaGQy67XIw/Jw==",
)


@pytest.mark.cosmosLong
@pytest.mark.cosmosAADLong
class TestCRUDContainerOperationsAsync(unittest.IsolatedAsyncioTestCase):
    """Change throughput on a fresh container and read it back."""

    async def asyncSetUp(self):
        self.client = CosmosClient(HOST, KEY)
        self.addAsyncCleanup(self.client.close)
        await self.client.__aenter__()
        self._db_id = "replace_tp_async_" + uuid.uuid4().hex[:8]
        self._container_id = "c_" + uuid.uuid4().hex[:8]
        self.database = await self.client.create_database(self._db_id)
        self.addAsyncCleanup(self.client.delete_database, self._db_id)
        self.container = await self.database.create_container(
            id=self._container_id,
            partition_key=PartitionKey(path="/pk"),
            offer_throughput=400,
        )

    async def test_replace_throughput_offer_with_int(self):
        """Throughput can be changed by passing a plain number.

        The container starts at 400 request units and is moved to 2500 by
        passing the integer directly, then read back.

        This is the shorthand form most callers reach for. It has to end up at
        the same place as the object form below.
        """
        collection = self.container

        new_throughput = ThroughputProperties(offer_throughput=2500)
        poller = await collection.begin_replace_throughput(new_throughput.offer_throughput)
        await poller.result()

        retrieve_throughput = await collection.get_throughput()
        assert getattr(retrieve_throughput, "offer_throughput") == getattr(new_throughput, "offer_throughput")

    async def test_replace_throughput_offer_with_object(self):
        """Throughput can be changed by passing a ``ThroughputProperties`` object.

        The same move from 400 to 2500 request units, expressed as an object
        rather than a number.

        Both forms are supported and must behave identically. Accepting the
        object but reading the wrong field off it would leave the container at
        its starting throughput while the call still appeared to succeed.
        """
        collection = self.container

        new_throughput = ThroughputProperties(offer_throughput=2500)
        poller = await collection.begin_replace_throughput(new_throughput)
        await poller.result()

        retrieve_throughput = await collection.get_throughput()
        assert getattr(retrieve_throughput, "offer_throughput") == getattr(new_throughput, "offer_throughput")

    async def test_negative_replace_throughput_with_all_configs_set(self):
        """Mixing fixed and autoscale settings is refused before anything is sent.

        A ``ThroughputProperties`` carrying both a fixed throughput and
        autoscale settings is contradictory, and raises a ``ValueError`` on the
        client rather than reaching the service.

        Failing early is the point. The two modes are mutually exclusive, so a
        request that carried both would have to pick one, and the caller would
        have no way of knowing which. This guard behaves the same on both
        engines.
        """
        collection = self.container

        new_throughput = ThroughputProperties(offer_throughput=2500, auto_scale_max_throughput=4000, auto_scale_increment_percent=5)

        with pytest.raises(ValueError):
            poller = await collection.begin_replace_throughput(new_throughput)
            await poller.result()


if __name__ == "__main__":
    unittest.main()
