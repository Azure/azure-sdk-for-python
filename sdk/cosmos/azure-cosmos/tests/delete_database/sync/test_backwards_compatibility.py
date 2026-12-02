# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""``delete_database`` with an etag and ``MatchConditions.IfModified`` deletes the database, and a later read returns 404."""

import unittest
import uuid

import pytest

from azure.core import MatchConditions
from azure.cosmos import CosmosClient
from azure.cosmos.exceptions import CosmosHttpResponseError
from common.throughput_fixtures import owned_database
from config.settings import TestSettings, unique_database_id


@pytest.mark.cosmosEmulator
class TestBackwardsCompatibility(unittest.TestCase):
    def test_delete_database_etag_match_condition_compatibility_rust(self):
        # Source: tests/test_backwards_compatibility.py::TestBackwardsCompatibility.test_etag_match_condition_compatibility
        with CosmosClient(TestSettings.host, TestSettings.masterKey, _backend="rust") as client:
            # ``create_database`` rejects etag and match_condition, so the database is created without them;
            # only ``delete_database`` gets them.
            with owned_database(client, unique_database_id("delete-backcompat")) as database:
                assert database is not None
                client.delete_database(
                    database.id, etag=str(uuid.uuid4()), match_condition=MatchConditions.IfModified
                )
                try:
                    database.read()
                    pytest.fail("Database read should have failed")
                except CosmosHttpResponseError as error:
                    assert error.status_code == 404
