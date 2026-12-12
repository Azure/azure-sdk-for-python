# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Sync ``test_upsert_item_none_options``.

Builds its own database + container through a key client; the tested operations run on the
data client (which uses Microsoft Entra ID when the tests are set up for it). Registers cleanup after acquisition, including
when setup fails.

Run: ``pytest --noconftest tests/upsert_item/sync/test_none_options.py -v``
"""
import unittest
import uuid

import pytest

from config.clients import create_data_client, create_setup_client

from azure.cosmos import PartitionKey


@pytest.mark.cosmosEmulator
class TestNoneOptions(unittest.TestCase):

    def setUp(self) -> None:
        # The key client provisions, the data
        # client (which uses Microsoft Entra ID when the tests are set up for it) runs the tested operations.
        self.key_client = create_setup_client()
        self.addCleanup(self.key_client.close)
        self.client = create_data_client()
        self.addCleanup(self.client.close)
        self._db_id = "upsert_none_opts_" + uuid.uuid4().hex
        self._container_id = "c_" + uuid.uuid4().hex[:8]
        self.key_database = self.key_client.create_database(self._db_id)
        self.addCleanup(self.key_client.delete_database, self._db_id)
        self.key_container = self.key_database.create_container(
            id=self._container_id,
            partition_key=PartitionKey(path="/pk"),
        )
        self.database = self.client.get_database_client(self._db_id)
        self.container = self.database.get_container_client(self._container_id)

    def test_upsert_item_none_options(self):
        """Verify upsert_item accepts None for supported optional kwargs and returns headers without an item body.

        The kwargs are session_token, initial_headers, etag, match_condition, priority, no_response and
        throughput_bucket.
        """
        item = {"id": str(uuid.uuid4()), "pk": "pk-value", "value": 5}
        upserted = self.container.upsert_item(
            item,
            session_token=None,
            initial_headers=None,
            etag=None,
            match_condition=None,
            priority=None,
            no_response=None,
            throughput_bucket=None,
        )
        assert upserted == {} and upserted.get_response_headers()["etag"]
