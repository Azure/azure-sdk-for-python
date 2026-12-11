# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Async live get_latest_session_token tests that do not split a partition.

These tests do not split partitions, but they run in the CI split pipeline. The forced
11000-RU split test is in a separate file; it runs only in the CI split pipeline, or locally
with COSMOS_SESSION_TOKEN_REAL_SPLIT=1.
"""

import random
import unittest
import uuid

import pytest

from azure.cosmos import PartitionKey
from config.clients import create_data_client_async, create_setup_client_async
from get_latest_session_token._fixtures import create_items_logical_pk_async, create_items_physical_pk_async


@pytest.mark.cosmosSplit
@pytest.mark.cosmosAADSplit
class TestLatestSessionTokenAsync(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        state = random.getstate()
        self.addCleanup(random.setstate, state)
        random.seed(0)
        # The key client owns the database and containers; the data client (Microsoft
        # Entra ID in Entra ID runs) writes items and reads tokens.
        self.key_client = create_setup_client_async()
        await self.key_client.__aenter__()
        self.addAsyncCleanup(self.key_client.close)
        self.client = create_data_client_async()
        await self.client.__aenter__()
        self.addAsyncCleanup(self.client.close)
        self.key_database = await self.key_client.create_database("session_token_" + uuid.uuid4().hex)
        self.addAsyncCleanup(self.key_client.delete_database, self.key_database.id)
        self.database = self.client.get_database_client(self.key_database.id)
        print(f"\nOwned token-test database: {self.key_database.id}")

    create_items_logical_pk_async = staticmethod(create_items_logical_pk_async)
    create_items_physical_pk_async = staticmethod(create_items_physical_pk_async)

    async def test_latest_session_token_hpk(self):
        container_ref = await self.key_database.create_container(
            "test_updated_session_token_hpk" + str(uuid.uuid4()),
            PartitionKey(path=["/state", "/city", "/zipcode"], kind="MultiHash"),
            offer_throughput=400)
        container = self.database.get_container_client(container_ref.id)
        feed_ranges_and_session_tokens = []
        previous_session_token = ""
        pk = ['CA', 'LA1', '90001']
        pk_feed_range = await container.feed_range_from_partition_key(pk)
        target_session_token, target_feed_range, previous_session_token = await self.create_items_physical_pk_async(container,
                                                                                                                     pk_feed_range,
                                                                                                                     previous_session_token,
                                                                                                                     feed_ranges_and_session_tokens,
                                                                                                                     True)
        session_token = await container.get_latest_session_token(feed_ranges_and_session_tokens, target_feed_range)
        assert session_token == target_session_token
        await self.key_database.delete_container(container.id)

    async def test_latest_session_token_logical_hpk(self):
        container_ref = await self.key_database.create_container(
            "test_updated_session_token_from_logical_hpk" + str(uuid.uuid4()),
            PartitionKey(path=["/state", "/city", "/zipcode"], kind="MultiHash"),
            offer_throughput=400)
        container = self.database.get_container_client(container_ref.id)
        feed_ranges_and_session_tokens = []
        previous_session_token = ""
        target_pk = ['CA', 'LA1', '90001']
        target_feed_range = await container.feed_range_from_partition_key(target_pk)
        target_session_token, previous_session_token = await self.create_items_logical_pk_async(container, target_feed_range,
                                                                                                previous_session_token,
                                                                                                feed_ranges_and_session_tokens,
                                                                                                True)
        session_token = await container.get_latest_session_token(feed_ranges_and_session_tokens, target_feed_range)
        assert session_token == target_session_token
        await self.key_database.delete_container(container.id)
