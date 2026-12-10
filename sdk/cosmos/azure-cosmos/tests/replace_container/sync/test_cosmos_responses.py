# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check that replace_container returns response headers when asked for the container properties."""

import uuid

import pytest

from azure.cosmos import CosmosClient
from azure.cosmos.partition_key import PartitionKey
from replace_container._container_setup import SyncReplacementCase


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
class TestCosmosResponses(SyncReplacementCase):
    def _create_key_client(self):
        return CosmosClient(self.host, self.key)

    def test_replace_container_headers(self):
        """``replace_container`` with ``return_properties`` returns populated headers.

        The same return-shape rule as create, on the replace path: the second
        half of the returned pair carries the response headers a customer reads
        the request unit charge from, and it must not be empty.
        """
        first_response = self.test_database.create_container_if_not_exists(id="responses_test" + str(uuid.uuid4()),
                                                        partition_key=PartitionKey(path="/company"))
        second_response = self.test_database.replace_container(first_response.id,
                                                               partition_key=PartitionKey(path="/company"), return_properties=True)
        assert len(second_response[1].get_response_headers()) > 0
