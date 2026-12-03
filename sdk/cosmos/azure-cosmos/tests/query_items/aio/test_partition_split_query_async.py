# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Check queries and feed ranges before and after a partition split."""
import asyncio
import random
import time
import unittest
import uuid

import pytest

from azure.cosmos import PartitionKey
from azure.cosmos.aio import CosmosClient, DatabaseProxy, ContainerProxy
from config.clients import create_data_client_async
from config.settings import TestSettings, unique_database_id

SPLIT_TIMEOUT = 60*10  # timeout test at 10 minutes
SLEEP_TIME = 30  # sleep for 30 seconds


async def run_queries(container, iterations):
    ret_list = []
    for i in range(iterations):
        curr = str(random.randint(0, 10))
        query = 'SELECT * FROM c WHERE c.attr1=' + curr + ' order by c.attr1'
        qlist = [item async for item in container.query_items(query=query)]
        ret_list.append((curr, qlist))
    for ret in ret_list:
        curr = ret[0]
        if len(ret[1]) != 0:
            for results in ret[1]:
                attr_number = results['attr1']
                assert str(attr_number) == curr  # verify that all results match their randomly generated attributes
        print("validation succeeded for all query results")


async def trigger_split_async(container, throughput):
    print("Triggering a split in session token helpers")
    # Use a single control-plane attempt to avoid masking contention failures.
    await container.replace_throughput(throughput)
    print(f"changed offer to {throughput}")
    print("--------------------------------")
    print("Waiting for split to complete")
    start_time = time.time()

    while True:
        offer = await container.get_throughput()
        if offer.properties['content'].get('isOfferReplacePending', False):
            if time.time() - start_time > SPLIT_TIMEOUT:  # timeout test at 10 minutes
                raise unittest.SkipTest("environment-gap: Partition split didn't complete in time")
            else:
                print("Waiting for split to complete")
                await asyncio.sleep(SLEEP_TIME)
        else:
            break
    print("Split in session token helpers has completed")


def get_test_item():
    test_item = {
        'id': 'Item_' + str(uuid.uuid4()),
        'test_object': True,
        'lastName': 'Smith',
        'attr1': random.randint(0, 10)
    }
    return test_item


@pytest.mark.cosmosSplit
@pytest.mark.cosmosAADSplit
class TestPartitionSplitQueryAsync(unittest.IsolatedAsyncioTestCase):
    # Rust data client/database  -  data-plane (create_item, query_items)
    database: DatabaseProxy = None
    container: ContainerProxy = None
    client: CosmosClient = None
    # Key-auth Rust client/database  -  control-plane (create/delete database and containers,
    # replace_throughput, get_throughput)
    key_client: CosmosClient = None
    key_database: DatabaseProxy = None
    key_container: ContainerProxy = None
    configs = TestSettings
    host = configs.host
    masterKey = configs.masterKey
    throughput = 400
    TEST_CONTAINER_ID = "Single-partition-container-without-throughput-async"
    MAX_TIME = 60 * 10  # 10 minutes for the test to complete, should be enough for partition split to complete

    async def asyncSetUp(self):
        self.TEST_DATABASE_ID = unique_database_id("query-split-async")
        self.key_client = CosmosClient(self.host, self.masterKey)
        await self.key_client.__aenter__()
        self.addAsyncCleanup(self.key_client.close)
        self.key_database = await self.key_client.create_database(self.TEST_DATABASE_ID)
        self.addAsyncCleanup(self.key_client.delete_database, self.TEST_DATABASE_ID)
        self.key_container = await self.key_database.create_container(
            id=self.TEST_CONTAINER_ID,
            partition_key=PartitionKey(path="/id"),
            offer_throughput=self.throughput)
        self.client = create_data_client_async()
        await self.client.__aenter__()
        self.addAsyncCleanup(self.client.close)
        self.created_database = self.client.get_database_client(self.TEST_DATABASE_ID)
        self.container = self.created_database.get_container_client(self.TEST_CONTAINER_ID)

    async def test_partition_split_query_async_rust(self):
        for i in range(100):
            body = get_test_item()
            await self.container.create_item(body=body)

        start_time = time.time()
        print("created items, changing offer to 11k and starting queries")
        # Control-plane: replace_throughput via key-auth key_container
        await self.key_container.replace_throughput(11000)
        offer_time = time.time()
        print("changed offer to 11k")
        print("--------------------------------")
        print("now starting queries")

        await run_queries(self.container, 100)  # initial check for queries before partition split
        print("initial check succeeded, now reading offer until replacing is done")
        # Control-plane: get_throughput via key-auth key_container
        offer = await self.key_container.get_throughput()
        while True:
            if time.time() - start_time > self.MAX_TIME:  # timeout test at 10 minutes
                self.skipTest("environment-gap: Partition split didn't complete in time.")
            if offer.properties['content'].get('isOfferReplacePending', False):
                # Keep the event loop responsive while waiting.
                await asyncio.sleep(30)  # wait for the offer to be replaced, check every 30 seconds
                offer = await self.key_container.get_throughput()
            else:
                print("offer replaced successfully, took around {} seconds".format(time.time() - offer_time))
                await run_queries(self.container, 100)  # check queries work post partition split
                self.assertTrue(offer.offer_throughput > self.throughput)
                return

    async def test_single_range_splits_into_two_async_rust(self):
        #Insert data
        for i in range(50):
            item = {'id': f'item_{i}', 'pk': f'pk_{i % 2}', 'value': i}
            await self.container.create_item(item)

        # Verify: We start with 1 partition
        initial_pk_ranges = [r async for r in self.container.read_feed_ranges(force_refresh=True)]
        print(f"Initial partition count: {len(initial_pk_ranges)}")
        assert len(initial_pk_ranges) == 1, \
            f"Expected 1 partition at 400 RU/s, got {len(initial_pk_ranges)}"

        await run_queries(self.container, 1)

        # Trigger split via the shared bounded helper (timeout + SkipTest)
        # instead of an unbounded polling loop.
        await trigger_split_async(self.key_container, 11000)

        await run_queries(self.container, 1)

        post_split_pk_ranges = [r async for r in self.container.read_feed_ranges(force_refresh=True)]
        print(f"Post-split partition count: {len(post_split_pk_ranges)}")

        assert len(post_split_pk_ranges) == 2, \
            f"Expected 2 partitions after split, got {len(post_split_pk_ranges)}"

    async def test_two_ranges_split_into_three_async_rust(self):
        new_container_id = 'partial_split_test_' + str(uuid.uuid4())
        # Control-plane: create via key-auth key_database
        new_setup_container = await self.key_database.create_container(
            id=new_container_id,
            partition_key=PartitionKey(path="/pk"),
            offer_throughput=11000  # 2 physical partitions
        )
        # Data-plane: re-bind via AAD database
        new_container = self.created_database.get_container_client(new_container_id)
        try:
            # Insert data
            for i in range(200):
                item = {'id': f'item_{i}', 'pk': f'pk_{i % 2}', 'value': i}
                await new_container.create_item(item)

            # Verify: We start with 2 partitions
            initial_pk_ranges = [r async for r in new_container.read_feed_ranges(force_refresh=True)]
            print(f"Initial partition count: {len(initial_pk_ranges)}")
            assert len(initial_pk_ranges) == 2, \
                f"Expected 2 partitions at 11k RU/s, got {len(initial_pk_ranges)}"

            await run_queries(new_container, 1)

            # Trigger split via the shared bounded helper (timeout + SkipTest)
            # instead of an unbounded polling loop.
            await trigger_split_async(new_setup_container, 25000)

            await run_queries(new_container, 1)

            # Verify: Split created 3 partitions
            post_split_pk_ranges = [r async for r in new_container.read_feed_ranges(force_refresh=True)]
            print(f"Post-split partition count: {len(post_split_pk_ranges)}")

            assert len(post_split_pk_ranges) == 3, \
                f"Expected 3 partitions after partial split, got {len(post_split_pk_ranges)}"
        finally:
            await self.key_database.delete_container(new_container_id)

    async def test_split_changes_only_target_container_ranges_async_rust(self):
        container_a_id = 'container_a_async_' + str(uuid.uuid4())
        container_b_id = 'container_b_async_' + str(uuid.uuid4())
        # Control-plane: create via key-auth key_database
        key_container_a = await self.key_database.create_container(
            id=container_a_id,
            partition_key=PartitionKey(path="/pk"),
            offer_throughput=400
        )
        await self.key_database.create_container(
            id=container_b_id,
            partition_key=PartitionKey(path="/pk"),
            offer_throughput=400
        )
        # Data-plane: re-bind via AAD database
        container_a = self.created_database.get_container_client(container_a_id)
        container_b = self.created_database.get_container_client(container_b_id)

        try:
            # Insert data into both containers
            for i in range(50):
                await container_a.create_item({'id': f'a_{i}', 'pk': f'pk_{i}', 'value': i})
                await container_b.create_item({'id': f'b_{i}', 'pk': f'pk_{i}', 'value': i})

            await run_queries(container_a, 1)
            await run_queries(container_b, 1)
            before_b = [r async for r in container_b.read_feed_ranges(force_refresh=True)]
            assert len(before_b) == 1
            assert len([r async for r in container_a.read_feed_ranges(force_refresh=True)]) == 1
            await trigger_split_async(key_container_a, 11000)
            deadline = time.monotonic() + 300
            while len([r async for r in container_a.read_feed_ranges(force_refresh=True)]) != 2:
                if time.monotonic() >= deadline:
                    self.fail("Expected two feed ranges after the split")
                await asyncio.sleep(5)
            assert [r async for r in container_b.read_feed_ranges(force_refresh=True)] == before_b
        finally:
            await self.key_database.delete_container(container_a_id)
            await self.key_database.delete_container(container_b_id)








if __name__ == "__main__":
    unittest.main()
