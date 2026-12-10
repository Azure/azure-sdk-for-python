# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Sync ``test_container_upsert_item_throughput_bucket``.

Builds its own database + container through a key client; the tested operations run on the
data client (which uses Microsoft Entra ID when the tests are set up for it).

Run: ``pytest --noconftest tests/upsert_item/sync/test_headers.py -v``
"""
import unittest
from unittest.mock import patch
import uuid

import pytest

from config.clients import create_data_client, create_setup_client

from azure.cosmos import PartitionKey, _rust, exceptions


# The throughput bucket each request asks for.
request_throughput_bucket_number = 3


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
class TestHeaders(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        # The key client provisions, the data
        # client (which uses Microsoft Entra ID when the tests are set up for it) runs the tested operations.
        cls.key_client = create_setup_client()
        cls.client = create_data_client()
        cls._db_id = "upsert_headers_" + uuid.uuid4().hex[:8]
        cls._container_id = "c_" + uuid.uuid4().hex[:8]
        cls.database = cls.key_client.create_database(cls._db_id)
        cls.container = cls.database.create_container(
            id=cls._container_id,
            partition_key=PartitionKey(path="/pk"),
        )
        cls.data_database = cls.client.get_database_client(cls._db_id)
        cls.data_container = cls.data_database.get_container_client(cls._container_id)

    @classmethod
    def tearDownClass(cls):
        try:
            cls.key_client.delete_database(cls._db_id)
        except Exception:  # pylint: disable=broad-except
            pass
        cls.client.close()
        cls.key_client.close()

    def test_container_upsert_item_throughput_bucket(self):
        """Verify the operation prepares the requested throughput bucket."""
        with patch.object(_rust, "upsert_item", wraps=_rust.upsert_item) as operation:
            self.data_container.upsert_item(
                body={'id': '1' + str(uuid.uuid4()), 'pk': 'mypk'},
                throughput_bucket=request_throughput_bucket_number,
            )
        self.assertTrue(operation.called)
        for call in operation.call_args_list:
            self.assertEqual(call.args[1].settings.throughput_bucket, request_throughput_bucket_number)

    def test_container_delete_all_items_by_partition_key_throughput_bucket(self):
        # Control-plane container creation.
        created_collection_ref = self.database.create_container(
            id='test_delete_all_items_by_partition_key_' + str(uuid.uuid4()),
            partition_key=PartitionKey(path='/pk', kind='Hash'))
        data_collection = self.data_database.get_container_client(created_collection_ref.id)

        # Create two partition keys
        partition_key1 = "{}-{}".format("Partition Key 1", str(uuid.uuid4()))
        partition_key2 = "{}-{}".format("Partition Key 2", str(uuid.uuid4()))

        # add items for partition key 1
        for i in range(1, 3):
            data_collection.upsert_item(
                dict(id="item{}".format(i), pk=partition_key1))

        # add items for partition key 2
        data_collection.upsert_item(dict(id="item{}".format(3), pk=partition_key2))

        try:
            # delete all items for partition key 1
            with patch.object(_rust, "delete_all_items_by_partition_key",
                              wraps=_rust.delete_all_items_by_partition_key) as operation:
                data_collection.delete_all_items_by_partition_key(
                    partition_key1,
                    throughput_bucket=request_throughput_bucket_number)
            self.assertEqual(operation.call_args.args[1].settings.throughput_bucket, request_throughput_bucket_number)
        except exceptions.CosmosHttpResponseError as e:
            error_text = " ".join(
                message for message in (getattr(e, "http_error_message", None), str(e))
                if message
            ).lower()
            if e.status_code == 400 and "partition key delete feature is disabled" in error_text:
                pytest.skip("environment-gap: partition-key deletion is disabled on this account.")
            raise
        finally:
            self.database.delete_container(created_collection_ref.id)
