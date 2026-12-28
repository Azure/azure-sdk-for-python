# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""``delete_database`` supports only If-Match, so ``MatchConditions.IfModified`` raises ``TypeError``
before anything is sent, and the database is kept."""

import unittest
import uuid

import pytest

from azure.core import MatchConditions
from azure.cosmos import CosmosClient
from common.throughput_fixtures import owned_database
from config.settings import TestSettings, unique_database_id


@pytest.mark.cosmosEmulator
class TestBackwardsCompatibility(unittest.TestCase):
    def test_delete_database_if_modified_is_rejected_before_sending(self):
        with CosmosClient(TestSettings.host, TestSettings.masterKey) as client:
            # ``create_database`` rejects etag and match_condition, so the database is created without them;
            # only ``delete_database`` gets them.
            with owned_database(client, unique_database_id("delete-backcompat")) as database:
                assert database is not None
                with pytest.raises(TypeError, match=(
                    r"delete_database\(\) does not support If-None-Match conditions\. "
                    r"To delete only if the database ETag still matches, pass etag with MatchConditions\.IfNotModified\."
                )):
                    client.delete_database(
                        database.id, etag=str(uuid.uuid4()), match_condition=MatchConditions.IfModified
                    )
                assert (database.read())["id"] == database.id
