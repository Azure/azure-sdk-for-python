# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Checks that a container read returns response headers."""

import uuid

import pytest
from azure.cosmos import PartitionKey
from read_container._container_setup import SyncContainerReadCase

# TODO: add more tests in this file once we have response headers in control plane operations
# TODO: add query tests once those changes are available

@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
class TestCosmosResponses(SyncContainerReadCase):
    def test_container_read_headers(self):
        container = self.test_database.create_container(id="responses_test" + str(uuid.uuid4()),
                                                       partition_key=PartitionKey(path="/company"))
        first_response = container.read()
        assert len(first_response.get_response_headers()) > 0
