# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""``create_container_if_not_exists`` does not support conditions, so ``etag`` with
``match_condition`` raises ``TypeError`` before anything is sent, and no container is created.
"""

import uuid

import pytest
from azure.core import MatchConditions
from azure.cosmos import PartitionKey
from azure.cosmos.exceptions import CosmosResourceNotFoundError
from config.clients import create_setup_client
from create_container._setup import SyncCreationCase


@pytest.mark.cosmosEmulator
class TestBackwardsCompatibility(SyncCreationCase):
    def _create_client(self):
        return create_setup_client()

    def test_etag_match_condition_is_rejected_before_sending_rust(self):
        container_id = str(uuid.uuid4())
        with pytest.raises(TypeError, match=r"create_container_if_not_exists\(\) does not support If-Match conditions"):
            self.databaseForTest.create_container_if_not_exists(
                container_id,
                PartitionKey(path="/pk"),
                etag=str(uuid.uuid4()),
                match_condition=MatchConditions.IfNotModified,
            )
        with pytest.raises(CosmosResourceNotFoundError):
            self.databaseForTest.get_container_client(container_id).read()
