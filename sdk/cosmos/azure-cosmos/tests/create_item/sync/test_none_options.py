# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Live test: ``create_item`` accepts ``None`` for its optional settings.

The test creates its own database and container with the account key. Once the
database has been created, it is deleted at the end, even if a later setup step
fails. Item calls use the configured key or Azure AD sign-in.

Run with::

    pytest --noconftest tests/create_item/sync/test_none_options.py -v
"""
import unittest
import uuid

import pytest

from azure.cosmos import PartitionKey
from config.clients import create_data_client, create_setup_client


@pytest.mark.cosmosEmulator
class TestNoneOptions(unittest.TestCase):

    def setUp(self) -> None:
        self.key_client = create_setup_client(_backend="rust")
        self.addCleanup(self.key_client.close)
        self.client = create_data_client(_backend="rust")
        self.addCleanup(self.client.close)
        self._db_id = "create_none_options_" + uuid.uuid4().hex
        self._container_id = "c_" + uuid.uuid4().hex[:8]
        key_database = self.key_client.create_database(self._db_id)
        self.addCleanup(self.key_client.delete_database, self._db_id)
        key_database.create_container(
            id=self._container_id,
            partition_key=PartitionKey(path="/pk"),
        )
        self.database = self.client.get_database_client(self._db_id)
        self.container = self.database.get_container_client(self._container_id)

    def test_container_create_item_none_options_rust(self):
        # Source: tests/test_none_options.py::TestNoneOptions.test_container_create_item_none_options
        # Trigger settings are left out: create_item refuses them, even when
        # they are None.
        item = {"id": str(uuid.uuid4()), "pk": "pk-value", "value": 1}
        created = self.container.create_item(
            item,
            indexing_directive=None,
            enable_automatic_id_generation=False,
            session_token=None,
            initial_headers=None,
            priority=None,
            no_response=None,
            retry_write=None,
            throughput_bucket=None,
        )
        assert created["id"] == item["id"]
