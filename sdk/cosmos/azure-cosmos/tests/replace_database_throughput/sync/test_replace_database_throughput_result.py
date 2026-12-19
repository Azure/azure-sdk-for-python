# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Database ``begin_replace_throughput`` stores the new shared throughput and reports it faithfully."""
from __future__ import annotations

import os
import uuid

import pytest

from azure.cosmos import CosmosClient
from common._operation_checks import run_operation
from common.throughput_fixtures import owned_database

pytestmark = pytest.mark.cosmosEmulator


def _key_client():
    return CosmosClient(os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"])


@pytest.fixture
def database_id():
    """A database with 1000 RU/s of shared throughput, deleted after the test."""
    with _key_client() as client:
        with owned_database(client, "repl_db_" + uuid.uuid4().hex, offer_throughput=1000) as database:
            yield database.id


def test_replace_database_throughput_returns_new_value_and_headers(database_id):
    """The returned offer reports 2000 RU/s with response headers, and clearing the headers copy leaves them intact."""
    with _key_client() as client:
        database = client.get_database_client(database_id)
        updated = run_operation(client, lambda: database.begin_replace_throughput(2000)).result()

        assert updated.offer_throughput == 2000
        assert updated.properties["content"]["offerThroughput"] == 2000
        headers = updated.get_response_headers()
        assert float(headers["x-ms-request-charge"]) > 0
        headers.clear()
        assert updated.get_response_headers()["x-ms-activity-id"]
        assert database.get_throughput().offer_throughput == 2000


def test_replace_database_throughput_persists_new_value(database_id):
    """After replacing shared throughput, a later get_throughput returns the new 3000 RU/s."""
    with _key_client() as client:
        database = client.get_database_client(database_id)
        run_operation(client, lambda: database.begin_replace_throughput(3000)).result()

    with _key_client() as reader:
        persisted = reader.get_database_client(database_id).get_throughput()

    assert persisted.offer_throughput == 3000
    assert persisted.auto_scale_max_throughput is None
