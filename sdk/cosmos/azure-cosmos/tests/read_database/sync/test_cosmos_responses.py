# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Checks that a database read returns response headers.

What it protects: a customer calling ``db.read()`` gets a result they can pull
response headers off (``get_response_headers()``). Those headers carry the
request charge and the activity id -- what customers use to track cost and to
identify one request when opening a support case. An empty header map means the
call worked but is untraceable and its cost is invisible.
"""
import os
import unittest
import uuid

import pytest

from azure.cosmos import CosmosClient


HOST = os.environ.get("ACCOUNT_HOST", "https://localhost:8081/")
KEY = os.environ.get(
    "ACCOUNT_KEY",
    "C2y6yDjf5/R+ob0N8A7Cgv30VRDJIWEHLM+4QDU5DE2nQ9nDuVTqobD4b8mGGyPMbIZnqyMsEcaGQy67XIw/Jw==",
)

# TODO: add more tests in this file once we have response headers in control plane operations
# TODO: add query tests once those changes are available

@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
class TestCosmosResponses(unittest.TestCase):

    def setUp(self):
        self.client = CosmosClient(HOST, KEY)
        self.addCleanup(self.client.close)

    def test_database_read_headers(self):
        """Reading a database returns populated response headers.

        ``read`` is the plainest operation there is, and its headers still
        carry the request unit charge. A read path that rebuilds the response
        from the body alone would lose them.
        """
        database_id = "responses_test" + str(uuid.uuid4())
        self.addCleanup(self.client.delete_database, database_id)
        db = self.client.create_database(id=database_id)
        first_response = db.read()
        assert len(first_response.get_response_headers()) > 0
