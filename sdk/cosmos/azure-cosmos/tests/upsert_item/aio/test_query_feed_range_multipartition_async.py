# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Async full-partition-key feed-range pagination test, which seeds items with upsert_item.

The autouse class fixture owns a unique database (``DATABASE_ID``) and always deletes it;
the test creates its own MultiHash container in it. The original module's 5-partition repro
container is not used by these tests, so it is not created.
"""

import unittest
import uuid
from typing import List

import pytest
import pytest_asyncio

from azure.cosmos import documents, exceptions
from azure.cosmos import http_constants
from azure.cosmos.aio import CosmosClient
from query_items._feed_range_helpers import decode_composite_checkpoint
from azure.cosmos.partition_key import PartitionKey
from config.clients import create_data_client_async, create_setup_client_async
from config.resources import wait_for_container_aad_async
from config.settings import TestSettings, unique_database_id

DATABASE_ID = unique_database_id("upsert-feed-range-mp-async")


def _client() -> CosmosClient:
    """Return a data-plane client. Uses AAD when COSMOS_TEST_DATA_AUTH_MODE=aad,
    key auth otherwise, so the AAD lane actually exercises AAD."""
    return create_data_client_async()


@pytest_asyncio.fixture(scope="class", autouse=True)
async def setup_and_teardown_async():
    client = CosmosClient(TestSettings.host, TestSettings.masterKey)
    try:
        await client.create_database(DATABASE_ID)
        try:
            yield
        finally:
            await client.delete_database(DATABASE_ID)
    finally:
        await client.close()


@pytest.mark.cosmosQuery
@pytest.mark.cosmosAADQuery
@pytest.mark.asyncio
@pytest.mark.usefixtures("setup_and_teardown_async")
class TestFeedRangeMultiPartitionAsync:
    """Queries scoped to a feed range."""

    async def test_full_partition_key_query_pagination_resume_and_count_is_index_only_async(self):
        await self._check_paging(resume_via_partition_key=False)

    @pytest.mark.skip(reason="driver-gap: a partition-key query rejects an ordered feed-range token with 500/20203.")
    async def test_resume_feed_range_token_via_partition_key_async(self):
        await self._check_paging(resume_via_partition_key=True)

    async def _check_paging(self, *, resume_via_partition_key):
        # The account key creates and deletes the container; the upserts and queries under test
        # use the data client, which signs in with AAD in the AAD lane.
        setup_client = create_setup_client_async()
        client = _client()
        try:
            setup_db = setup_client.get_database_client(DATABASE_ID)
            container_id = "FeedRangeMultiPartitionAsyncFullPK-" + str(uuid.uuid4())
            await setup_db.create_container(
                id=container_id,
                partition_key=PartitionKey(
                    path=['/state', '/city', '/zipcode'],
                    kind=documents.PartitionKind.MultiHash),
                offer_throughput=400,
            )
            try:
                await wait_for_container_aad_async(DATABASE_ID, container_id, key=['aad-readiness'] * 3, query=True)
                created_container = client.get_database_client(DATABASE_ID).get_container_client(container_id)
                full_key = ['CA', 'Oxnard', '93033']
                for i in range(25):
                    await created_container.upsert_item({
                        'id': f'full-pk-doc-async-{i:03d}',
                        'state': full_key[0],
                        'city': full_key[1],
                        'zipcode': full_key[2],
                        'value': i,
                    })
                for i in range(5):
                    await created_container.upsert_item({
                        'id': f'other-doc-async-{i:03d}',
                        'state': 'WA',
                        'city': 'Seattle',
                        'zipcode': f'98{i:03d}',
                        'value': i,
                    })

                query = 'SELECT c.id FROM c ORDER BY c.id'
                query_iterable = created_container.query_items(
                    query=query,
                    partition_key=full_key,
                    max_item_count=7,
                )

                pager = query_iterable.by_page()
                first_page_iter = await pager.__anext__()
                first_page = [it async for it in first_page_iter]
                assert first_page, (
                    "first page must contain at least one item to exercise resume")
                token = pager.continuation_token
                assert token, (
                    "expected a non-empty continuation token after page 1 to "
                    "exercise the resume path")

                expected_remaining_ids: List[str] = []
                async for page in pager:
                    expected_remaining_ids.extend(
                        [it['id'] async for it in page])

                resumed_remaining_ids: List[str] = []
                async for page in query_iterable.by_page(token):
                    resumed_remaining_ids.extend(
                        [it['id'] async for it in page])

                assert expected_remaining_ids == resumed_remaining_ids, (
                    "Pages returned after resuming from the continuation token "
                    "must match the pages returned by draining a fresh iterator")

                baseline_ids: List[str] = []
                async for item in created_container.query_items(
                        query=query, partition_key=full_key):
                    baseline_ids.append(item['id'])
                fetched_ids = [item['id'] for item in first_page] + resumed_remaining_ids
                assert baseline_ids == fetched_ids, (
                    "Page 1 plus the resumed pages must equal the baseline "
                    "documents for this partition key in the same order")

                count_iterable = created_container.query_items(
                    query="SELECT VALUE COUNT(1) FROM c",
                    partition_key=full_key,
                    populate_query_metrics=True,
                )
                count_pager = count_iterable.by_page()
                count_pages = []
                async for page in count_pager:
                    count_pages.append([item async for item in page])
                assert count_pages == [[25]]
                assert count_pager.continuation_token is None

                count_headers = count_iterable.get_response_headers()
                count_metrics = dict(
                    entry.split("=", 1)
                    for entry in count_headers[http_constants.HttpHeaders.QueryMetrics].split(";")
                    if entry
                )
                assert int(count_metrics["retrievedDocumentCount"]) == 0
                assert int(count_metrics["retrievedDocumentSize"]) == 0
                assert float(count_metrics["indexUtilizationRatio"]) == 1.0
                assert float(count_headers[http_constants.HttpHeaders.RequestCharge]) < 20.0

                feed_range = await created_container.feed_range_from_partition_key(full_key)
                epk_pager = created_container.query_items(
                    query=query,
                    feed_range=feed_range,
                    max_item_count=7,
                ).by_page()
                epk_first_page_iter = await epk_pager.__anext__()
                epk_first_page = [item async for item in epk_first_page_iter]
                assert epk_first_page
                legacy_token = epk_pager.continuation_token
                assert legacy_token
                assert decode_composite_checkpoint(legacy_token) is None

                expected_epk_remaining_ids: List[str] = []
                async for page in epk_pager:
                    expected_epk_remaining_ids.extend(
                        [item['id'] async for item in page])

                resumed_ids: List[str] = []
                scope = {"partition_key": full_key} if resume_via_partition_key else {"feed_range": feed_range}
                resumed_pager = created_container.query_items(
                    query=query,
                    max_item_count=7,
                    **scope,
                ).by_page(legacy_token)
                async for page in resumed_pager:
                    resumed_ids.extend(
                        [item['id'] async for item in page])

                assert expected_epk_remaining_ids == resumed_ids
            finally:
                try:
                    await setup_db.delete_container(container_id)
                except exceptions.CosmosResourceNotFoundError:
                    pass
        finally:
            await client.close()
            await setup_client.close()


if __name__ == "__main__":
    unittest.main()
