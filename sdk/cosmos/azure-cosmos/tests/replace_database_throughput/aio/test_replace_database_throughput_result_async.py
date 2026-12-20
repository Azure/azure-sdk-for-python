# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Async database ``begin_replace_throughput`` reports the new shared throughput faithfully."""
from __future__ import annotations

import os
import uuid

import pytest

from azure.cosmos import CosmosClient
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from common._operation_checks import run_operation_async
from common.throughput_fixtures import owned_database

pytestmark = [pytest.mark.asyncio, pytest.mark.cosmosEmulator]


@pytest.fixture
def database_id():
    """A database with 1000 RU/s of shared throughput, deleted after the test."""
    with CosmosClient(os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"]) as client:
        with owned_database(client, "repl_db_a_" + uuid.uuid4().hex, offer_throughput=1000) as database:
            yield database.id


async def test_replace_database_throughput_returns_new_value_and_headers_async(database_id):
    """The returned offer reports 2000 RU/s with response headers, and clearing the headers copy leaves them intact."""
    async with AsyncCosmosClient(os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"]) as client:
        database = client.get_database_client(database_id)
        poller = await run_operation_async(client, lambda: database.begin_replace_throughput(2000))
        updated = await poller.result()

        assert updated.offer_throughput == 2000
        assert updated.properties["content"]["offerThroughput"] == 2000
        headers = updated.get_response_headers()
        assert float(headers["x-ms-request-charge"]) > 0
        headers.clear()
        assert updated.get_response_headers()["x-ms-activity-id"]
        assert (await database.get_throughput()).offer_throughput == 2000
