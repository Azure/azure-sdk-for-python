# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Async checks that ``read_feed_ranges`` reports one feed range for a small container.

The fixture provisions a container with a key and discovers its ranges
with the configured data credential.

Run with::

    pytest --noconftest tests/read_feed_ranges/aio/test_change_feed_async.py -v
"""
import pytest
import pytest_asyncio

from azure.cosmos import PartitionKey
from config.clients import create_data_client_async, create_setup_client_async
from config.settings import unique_database_id


@pytest_asyncio.fixture
async def setup():
    async with create_setup_client_async() as admin, create_data_client_async() as reader:
        db = await admin.create_database(unique_database_id("read-feed-ranges-async"))
        try:
            container = await db.create_container(id="orders", partition_key=PartitionKey("/pk"))
            yield reader.get_database_client(db.id).get_container_client(container.id)
        finally:
            await admin.delete_database(db.id)


@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosQuery
@pytest.mark.cosmosAADCircuitBreaker
@pytest.mark.asyncio
@pytest.mark.usefixtures("setup")
class TestChangeFeedAsync:
    async def test_get_feed_ranges(self, setup):
        """A container on a single physical partition reports exactly one feed range.

        Feed ranges are how a caller splits a change feed or a query across
        workers, so the count has to reflect the container's real layout.

        One is the correct answer for a small container. Returning none would
        leave a caller with nothing to iterate, and returning more than one
        would have workers processing ranges that do not exist.

        Note the method name carries no ``_async`` suffix even though this is
        the async copy; it keeps the same name as the sync test.
        """
        result = [feed_range async for feed_range in setup.read_feed_ranges()]
        assert len(result) == 1
