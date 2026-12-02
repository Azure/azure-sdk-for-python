# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Sync ``test_get_feed_ranges`` test against the ``_backend="rust"`` path.

The fixture provisions a container with a key and discovers its ranges
with the configured data credential. The class name and method name match the
source (apart from the method's ``_rust`` suffix) at ``tests/test_change_feed.py`` so
test IDs differ by path and method suffix.

Run with::

    pytest --noconftest tests/read_feed_ranges/sync/test_change_feed.py -v
"""
import pytest

from azure.cosmos import PartitionKey
from config.clients import create_data_client, create_setup_client
from config.settings import unique_database_id


@pytest.fixture(scope="class")
def setup():
    with create_setup_client() as admin, create_data_client(_backend="rust") as reader:
        db = admin.create_database(unique_database_id("read-feed-ranges"))
        try:
            container = db.create_container(id="orders", partition_key=PartitionKey("/pk"))
            yield reader.get_database_client(db.id).get_container_client(container.id)
        finally:
            admin.delete_database(db.id)


@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosQuery
@pytest.mark.cosmosAADCircuitBreaker
@pytest.mark.unittest
@pytest.mark.usefixtures("setup")
class TestChangeFeed:
    def test_get_feed_ranges_rust(self, setup):
        """A container on a single physical partition reports exactly one feed range.

        Feed ranges are how a caller splits a change feed or a query across
        workers, so the count has to reflect the container's real layout.

        One is the correct answer for a small container. Returning none would
        leave a caller with nothing to iterate, and returning more than one
        would have workers processing ranges that do not exist.
        """
        # Source: tests/test_change_feed.py::TestChangeFeed.test_get_feed_ranges
        result = list(setup.read_feed_ranges())
        assert len(result) == 1
