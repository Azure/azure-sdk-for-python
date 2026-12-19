# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Read items by dictionary and object reference.

The test uses the session database's shared multi-partition container, which
session setup created before any test runs.
"""

import unittest
import uuid

import pytest

from config.clients import create_data_client
from config.settings import TestSettings


@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosLong
@pytest.mark.cosmosAADCircuitBreaker
class TestCRUDOperations(unittest.TestCase):
    def setUp(self):
        # The data client (which uses Microsoft Entra ID when the tests are set up for it) does item work.
        self.client = create_data_client()
        self.addCleanup(self.client.close)
        self.container = self.client.get_database_client(TestSettings.TEST_DATABASE_ID).get_container_client(
            TestSettings.TEST_MULTI_PARTITION_CONTAINER_ID
        )

    def test_get_resource_with_dictionary_and_object(self):
        created_container = self.container
        created_item = created_container.create_item({'id': '1' + str(uuid.uuid4()), 'pk': 'pk'}, no_response=False)
        self.addCleanup(created_container.delete_item, created_item['id'], partition_key=created_item['pk'])

        # read item with id
        read_item = created_container.read_item(item=created_item['id'], partition_key=created_item['pk'])
        self.assertEqual(read_item['id'], created_item['id'])

        # read item with properties
        read_item = created_container.read_item(item=created_item, partition_key=created_item['pk'])
        self.assertEqual(read_item['id'], created_item['id'])
