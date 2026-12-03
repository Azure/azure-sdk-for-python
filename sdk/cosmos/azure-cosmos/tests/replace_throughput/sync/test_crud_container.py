# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Replace-throughput checks.

Why this file exists: when a customer changes a container's throughput, the SDK
reads the container's offer, changes the RU/s in it, and PUTs it back, then hands
back a ``ThroughputProperties`` showing the applied number. Customers and their
automation act on that returned number (a scaler confirms it took; a dashboard shows
the new capacity). If the Rust engine set the wrong number, wrote to the wrong
offer, or handed back a different object type, a capacity change could silently fail
or report the wrong value -- at exactly the moment (a sale, a nightly load) the
change was meant to protect.

Mixed-setting rejection now expects ``ValueError`` instead of the original ``KeyError``.
They set throughput to a fixed 2500 RU/s (as an int and as a ``ThroughputProperties``) and
confirm ``get_throughput`` reads 2500 back, and they confirm that a ``ThroughputProperties``
mixing fixed and autoscale settings raises ``ValueError`` before any write. Fixed absolute
values (not read-then-add) keep the request deterministic.

Self-contained: builds its own database + container in ``setUp`` and deletes them in
``tearDown``. The container is created with dedicated throughput because
``replace_throughput`` only has an offer to change when the container owns one.

Run with::

    pytest --noconftest tests/replace_throughput/sync/test_crud_container.py -v
"""
import os
import unittest
import uuid

import pytest

from azure.cosmos import CosmosClient, PartitionKey, ThroughputProperties


HOST = os.environ.get("ACCOUNT_HOST", "https://localhost:8081/")
KEY = os.environ.get(
    "ACCOUNT_KEY",
    "C2y6yDjf5/R+ob0N8A7Cgv30VRDJIWEHLM+4QDU5DE2nQ9nDuVTqobD4b8mGGyPMbIZnqyMsEcaGQy67XIw/Jw==",
)


@pytest.mark.cosmosLong
class TestCRUDContainerOperations(unittest.TestCase):
    """Change throughput on a fresh container and read it back."""

    def setUp(self) -> None:
        self.client = CosmosClient(HOST, KEY)
        self._db_id = "legacy_replace_tp_" + uuid.uuid4().hex[:8]
        self._container_id = "c_" + uuid.uuid4().hex[:8]
        self.database = self.client.create_database(self._db_id)
        self.container = self.database.create_container(
            id=self._container_id,
            partition_key=PartitionKey(path="/pk"),
            offer_throughput=400,
        )

    def tearDown(self) -> None:
        try:
            self.client.delete_database(self._db_id)
        finally:
            self.client.close()

    def test_replace_throughput_offer_with_int_rust(self):
        """Throughput can be changed by passing a plain number.

        The container starts at 400 request units and is moved to 2500 by
        passing the integer directly, then read back.

        This is the shorthand form most callers reach for. It has to end up at
        the same place as the object form below.
        """
        collection = self.container

        new_throughput = ThroughputProperties(offer_throughput=2500)
        collection.replace_throughput(new_throughput.offer_throughput)

        retrieve_throughput = collection.get_throughput()
        assert getattr(retrieve_throughput, "offer_throughput") == getattr(new_throughput, "offer_throughput")

    def test_replace_throughput_offer_with_object_rust(self):
        """Throughput can be changed by passing a ``ThroughputProperties`` object.

        The same move from 400 to 2500 request units, expressed as an object
        rather than a number.

        Both forms are supported and must behave identically. Accepting the
        object but reading the wrong field off it would leave the container at
        its original throughput while the call still appeared to succeed.
        """
        collection = self.container

        new_throughput = ThroughputProperties(offer_throughput=2500)
        collection.replace_throughput(new_throughput)

        retrieve_throughput = collection.get_throughput()
        assert getattr(retrieve_throughput, "offer_throughput") == getattr(new_throughput, "offer_throughput")

    def test_negative_replace_throughput_with_all_configs_set_rust(self):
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
            collection.replace_throughput(new_throughput)


if __name__ == "__main__":
    unittest.main()
