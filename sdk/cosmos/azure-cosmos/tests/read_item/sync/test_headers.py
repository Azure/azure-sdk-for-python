# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Sync read_item header tests: throughput bucket, integrated cache staleness and client ID.

The client ID and cache staleness tests read from a local test server that records the
request headers, so they check the values that were actually sent.

Self-contained: builds its own database + container in ``setUpClass``
and registers resource deletion and client closure as each is acquired. Reads ``ACCOUNT_HOST`` and
``ACCOUNT_KEY`` from the environment, defaulting to the local emulator when unset.

Run with::

    pytest --noconftest tests/read_item/sync/test_headers.py -v
"""
import unittest
from unittest.mock import patch
import uuid

import pytest

from azure.cosmos import CosmosClient, PartitionKey, _rust, http_constants
from _failover_test_gateway import failover_gateway
from config.clients import create_data_client, create_setup_client


# The throughput bucket each read asks for.
request_throughput_bucket_number = 3


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
class TestHeaders(unittest.TestCase):

    dedicated_gateway_max_age_thousand = 1000
    dedicated_gateway_max_age_million = 1000000
    dedicated_gateway_max_age_negative = -1

    @classmethod
    def setUpClass(cls):
        # The key client owns the database and container; the data client (which
        # uses Microsoft Entra ID when the tests are set up for it) does item work.
        cls.key_client = create_setup_client()
        cls.addClassCleanup(cls.key_client.close)
        cls.client = create_data_client()
        cls.addClassCleanup(cls.client.close)
        cls._db_id = "ri_headers_" + uuid.uuid4().hex[:8]
        cls._container_id = "c_" + uuid.uuid4().hex[:8]
        key_database = cls.key_client.create_database(cls._db_id)
        cls.addClassCleanup(cls.key_client.delete_database, cls._db_id)
        print(f"\nOwned read-test database: {cls._db_id}")
        key_database.create_container(
            id=cls._container_id,
            partition_key=PartitionKey(path="/pk"),
        )
        cls.container = cls.client.get_database_client(cls._db_id).get_container_client(cls._container_id)

    def test_container_read_item_throughput_bucket(self):
        """Verify the operation prepares the requested throughput bucket."""
        created_document = self.container.create_item(
            body={'id': '1' + str(uuid.uuid4()), 'pk': 'mypk'},
            no_response=False,
        )
        with patch.object(_rust, "read_item", wraps=_rust.read_item) as operation:
            self.container.read_item(
                item=created_document['id'],
                partition_key="mypk",
                throughput_bucket=request_throughput_bucket_number,
            )
        self.assertTrue(operation.called)
        for call in operation.call_args_list:
            self.assertEqual(call.args[1].settings.throughput_bucket, request_throughput_bucket_number)

    def test_negative_max_integrated_cache_staleness(self):
        """A read with a negative staleness raises ValueError."""
        with pytest.raises(ValueError):
            self.container.read_item(
                item="id-1", partition_key="pk-1",
                max_integrated_cache_staleness_in_ms=self.dedicated_gateway_max_age_negative,
            )

    def test_max_integrated_cache_staleness(self):
        """Each read sends its own cache staleness in the dedicated gateway max-age header."""
        headers = []
        ages = (self.dedicated_gateway_max_age_thousand, self.dedicated_gateway_max_age_million)
        with failover_gateway(200, read_headers=headers) as (options, _, item):
            with CosmosClient(**options) as client:
                container = client.get_database_client("db").get_container_client("coll")
                for age in ages:
                    assert container.read_item(item["id"], item["pk"], max_integrated_cache_staleness_in_ms=age) == item
        assert [h["x-ms-dedicatedgateway-max-age"] for h in headers] == [str(age) for age in ages]

    def test_client_id(self):
        """The client ID is sent on every request, including retries.

        The local test server fails the first read with 503 so the read is retried, and
        keeps the headers of both attempts.
        """
        headers = []
        with failover_gateway(503, read_headers=headers) as (options, _, item):
            with CosmosClient(**options) as client:
                container = client.get_database_client("db").get_container_client("coll")
                assert container.read_item(item["id"], item["pk"]) == item
        client_ids = [h.get(http_constants.HttpHeaders.ClientId) for h in headers]
        assert len(client_ids) == 2
        assert all(client_ids)
        # Both attempts come from the same client, so they carry the same ID.
        assert client_ids[0] == client_ids[1]
