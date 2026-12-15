# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Async query tests that seed items with upsert_item.

Setup owns a unique database with a multi-partition ``/pk`` container standing in for the
shared ``TEST_MULTI_PARTITION_CONTAINER_ID`` container, and always deletes it. A sync
key-auth client does control-plane work and an async data client does data-plane work.
"""
import unittest
import uuid

import pytest

import azure.cosmos.exceptions as exceptions
from azure.cosmos import _rust
from _fault_evidence import driver_handle
from query_items._feed_range_helpers import decode_composite_checkpoint
from azure.cosmos.aio import CosmosClient, DatabaseProxy, ContainerProxy
from azure.cosmos.partition_key import PartitionKey
from config.clients import create_data_client_async, create_setup_client
from config.settings import TestSettings, unique_database_id


@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosQuery
@pytest.mark.cosmosAADQuery
class TestQueryAsync(unittest.IsolatedAsyncioTestCase):
    created_db: DatabaseProxy = None
    created_container: ContainerProxy = None
    client: CosmosClient = None
    key_client = None
    key_db = None
    config = TestSettings
    TEST_CONTAINER_ID = config.TEST_MULTI_PARTITION_CONTAINER_ID

    @classmethod
    def setUpClass(cls):
        cls.TEST_DATABASE_ID = unique_database_id("upsert-query-async")
        # The SDK doesn't accept multiple_write_locations; the account's own setting decides
        # whether writes can go to more than one region, so it is not passed.
        cls.key_client = create_setup_client()
        cls.addClassCleanup(cls.key_client.close)
        cls.key_db = cls.key_client.create_database(cls.TEST_DATABASE_ID)
        cls.addClassCleanup(cls.key_client.delete_database, cls.TEST_DATABASE_ID)
        cls.key_db.create_container(
            id=cls.config.TEST_MULTI_PARTITION_CONTAINER_ID,
            partition_key=PartitionKey(path="/" + cls.config.TEST_CONTAINER_PARTITION_KEY),
            offer_throughput=cls.config.THROUGHPUT_FOR_5_PARTITIONS)

    async def asyncSetUp(self):
        self.client = create_data_client_async()
        await self.client.__aenter__()
        self.created_db = self.client.get_database_client(self.TEST_DATABASE_ID)

    async def asyncTearDown(self):
        await self.client.close()

    async def test_full_pk_continuation_emits_service_token_by_default_async(self):
        """Full partition-key queries return the older opaque continuation token format by default."""
        # The token is the opaque service form, not the new feed-range token: decode_composite_checkpoint
        # returns None only for the opaque form. Without this, changing the default token format
        # could break customers who stored an old token and replay it later.
        created_collection = self.created_db.get_container_client(self.config.TEST_MULTI_PARTITION_CONTAINER_ID)
        await created_collection.upsert_item(body={'pk': 'pk', 'id': str(uuid.uuid4())})
        await created_collection.upsert_item(body={'pk': 'pk', 'id': str(uuid.uuid4())})

        query_iterable = created_collection.query_items(
            query='SELECT * from c',
            partition_key='pk',
            max_item_count=1,
        )
        pager = query_iterable.by_page()
        await pager.__anext__()
        token = pager.continuation_token

        assert token is not None
        assert decode_composite_checkpoint(token) is None

    async def test_full_pk_service_token_replay_resumes_same_page_async(self):
        # Replaying that opaque continuation token must resume on the same next page. Without
        # this, a regression in opaque-token replay would drop or repeat results for customers
        # who page through query results.
        created_collection = self.created_db.get_container_client(self.config.TEST_MULTI_PARTITION_CONTAINER_ID)
        await created_collection.upsert_item(body={'pk': 'pk', 'id': str(uuid.uuid4())})
        await created_collection.upsert_item(body={'pk': 'pk', 'id': str(uuid.uuid4())})

        query_iterable = created_collection.query_items(
            query='SELECT * from c',
            partition_key='pk',
            max_item_count=1,
        )
        pager = query_iterable.by_page()
        await pager.__anext__()
        token = pager.continuation_token
        second_page = [item async for item in await pager.__anext__()][0]

        assert token is not None
        assert decode_composite_checkpoint(token) is None

        replay_pager = query_iterable.by_page(token)
        replay_second_page = [item async for item in await replay_pager.__anext__()][0]
        assert second_page['id'] == replay_second_page['id']

    async def test_cosmos_query_retryable_error_async(self):
        """A first-page 429 surfaces after retries run out, for single- and cross-partition queries."""
        rule = {
            "id": "throttle-query",
            "operation_type": "QueryItem",
            "container_id": self.TEST_CONTAINER_ID,
            "status_code": 429,
            "response_headers": {"x-ms-retry-after-ms": "1"},
        }
        # Also query without a partition key, so a swallowed 429 cannot become an empty result.
        for scope in ({"partition_key": "pk"}, {}):
            with self.subTest(scope=scope):
                # Count throttle retries without parallel requests to other regions.
                async with create_data_client_async(
                    retry_throttle_total=1, availability_strategy=False, _fault_injection_rules=[rule]
                ) as client:
                    container = client.get_database_client(self.TEST_DATABASE_ID).get_container_client(
                        self.TEST_CONTAINER_ID)
                    pages = container.query_items("SELECT * FROM c", **scope).by_page()
                    with pytest.raises(exceptions.CosmosHttpResponseError) as caught:
                        await pages.__anext__()
                    assert caught.value.status_code == 429
                    hits = _rust._debug_fault_injection_rule_hit_count(driver_handle(client), rule["id"])
                    # A single-partition query sends one request plus one retry; a cross-partition
                    # query may send requests to several partitions.
                    if scope:
                        assert hits == 2
                    else:
                        assert hits >= 2, hits


if __name__ == '__main__':
    unittest.main()
