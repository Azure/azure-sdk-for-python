# -*- coding: utf-8 -*-
# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

"""End-to-end test for read_items API."""
import asyncio
import unittest
import uuid
import pytest

import test_config
from azure.cosmos import PartitionKey
from azure.cosmos.aio import CosmosClient
from azure.cosmos.exceptions import CosmosHttpResponseError

@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
class TestReadItemsAsync(unittest.IsolatedAsyncioTestCase):
    """Test cases for the read_items API."""

    configs = test_config.TestConfig
    host = configs.host
    masterKey = configs.masterKey
    client: CosmosClient = None
    database = None
    container = None

    @classmethod
    def setUpClass(cls):
        if (cls.masterKey == '[YOUR_KEY_HERE]' or
                cls.host == '[YOUR_ENDPOINT_HERE]'):
            raise Exception(
                "You must specify your Azure Cosmos account values for "
                "'masterKey' and 'host' at the top of this class to run the "
                "tests.")

    async def asyncSetUp(self):
        # key-auth client for container lifecycle (control-plane)
        self.key_client, self.key_database, self.client, self.database = (
            test_config.TestConfig.create_test_clients_async(self.configs.TEST_DATABASE_ID))
        await self.key_client.__aenter__()
        await self.client.__aenter__()
        # container creation is control-plane
        container_ref = await self.key_database.create_container(
            id='read_container_' + str(uuid.uuid4()),
            partition_key=PartitionKey(path="/id")
        )
        self.container = self.database.get_container_client(container_ref.id)
        self._container_id = container_ref.id

    async def asyncTearDown(self):
        """Clean up async resources after each test."""
        if self._container_id:
            try:
                await self.key_database.delete_container(self._container_id)  # control-plane
            except CosmosHttpResponseError as e:
                if e.status_code != 404:
                    raise
        if self.client:
            await self.client.close()
        if self.key_client:
            await self.key_client.close()

    @staticmethod
    async def _create_item_with_retry(container, document, max_attempts=6):
        """Create an item with bounded retries for transient 429 throttling."""
        for attempt in range(max_attempts):
            try:
                await container.create_item(document)
                return
            except CosmosHttpResponseError as ex:
                if ex.status_code != 429 or attempt == max_attempts - 1:
                    raise

                retry_after_ms = 100
                if ex.headers and ex.headers.get('x-ms-retry-after-ms'):
                    retry_after_ms = int(ex.headers.get('x-ms-retry-after-ms'))

                # Respect server retry hints and add a small exponential backoff to reduce burst retries.
                backoff_seconds = max(retry_after_ms / 1000.0, 0.05) * (2 ** min(attempt, 3))
                await asyncio.sleep(backoff_seconds)

    @staticmethod
    async def _create_records_for_read_items(container, count, id_prefix="item"):
        """Helper to create items and return a list for read_items."""
        items_to_read = []
        item_ids = []
        documents = []
        for i in range(count):
            doc_id = f"{id_prefix}_{i}_{uuid.uuid4()}"
            item_ids.append(doc_id)
            items_to_read.append((doc_id, doc_id))
            documents.append({'id': doc_id, 'data': i})

        # Avoid creating thousands of concurrent writes that can exceed RU budget in live AAD lanes.
        max_parallel_writes = 16 if count >= 1000 else 32
        semaphore = asyncio.Semaphore(max_parallel_writes)

        async def create_one(document):
            async with semaphore:
                await TestReadItemsAsync._create_item_with_retry(container, document)

        chunk_size = max_parallel_writes * 4
        for i in range(0, len(documents), chunk_size):
            chunk = documents[i:i + chunk_size]
            await asyncio.gather(*(create_one(doc) for doc in chunk))

        return items_to_read, item_ids


    async def test_read_items_multiple_physical_partitions_and_hook_async(self):
        """Tests async read_items on a container with multiple physical partitions and verifies response_hook."""
        # Create a container with high throughput to force multiple physical partitions
        # control-plane container creation
        container_ref = await self.key_database.create_container(
            id='multi_partition_container_async_' + str(uuid.uuid4()),
            partition_key=PartitionKey(path="/pk"),
            offer_throughput=11000
        )
        multi_partition_container = self.database.get_container_client(container_ref.id)
        try:
            # 1. Verify that we have more than one physical partition
            # We must consume the async iterator to get the list of partition key ranges.
            pk_ranges = [
                pk_range async for pk_range in
                multi_partition_container.read_feed_ranges()
            ]
            self.assertGreater(len(pk_ranges), 1, "Container should have multiple physical partitions.")


            # 2. Create items across different logical partitions
            creation_tasks = []
            items_to_read = []
            all_item_ids = set()
            for i in range(200):
                doc_id = f"item_{i}_{uuid.uuid4()}"
                pk = i % 2
                all_item_ids.add(doc_id)
                task = multi_partition_container.create_item({'id': doc_id, 'pk': pk, 'data': i})
                creation_tasks.append(task)
                items_to_read.append((doc_id, pk))
            await asyncio.gather(*creation_tasks)

            # 3. Check item distribution across physical partitions
            partition_item_map = {}
            for pk_range_id, pk_range in enumerate(pk_ranges):
                # Query items within this specific physical partition
                items_in_partition = [
                    item async for item in multi_partition_container.query_items(
                        "SELECT c.id FROM c",
                        feed_range=pk_range
                    )
                ]
                if items_in_partition:
                    partition_item_map[pk_range_id] = {item['id'] for item in items_in_partition}

            # Assert that items were created on more than one physical partition
            self.assertGreater(len(partition_item_map), 1,
                               "Items were not distributed across multiple physical partitions.")

            # 3. Set up a response hook to capture both headers and results
            hook_captured_data = {}

            def response_hook(headers, results_list):
                hook_captured_data['headers'] = headers
                hook_captured_data['results'] = results_list
                hook_captured_data['call_count'] = hook_captured_data.get('call_count', 0) + 1

            # 4. Execute read_items with the hook
            read_items_result = await multi_partition_container.read_items(
                items=items_to_read,
                response_hook=response_hook
            )

            # 5. Verify the response_hook was called correctly
            self.assertEqual(hook_captured_data.get('call_count'), 1,
                             "Response hook should be called exactly once.")

            # Verify the headers passed to the hook
            hook_headers = hook_captured_data.get('headers', {})
            self.assertIn('x-ms-request-charge', hook_headers)
            self.assertGreater(float(hook_headers['x-ms-request-charge']), 0)

            # Verify the CosmosList passed to the hook
            hook_results = hook_captured_data.get('results')
            self.assertIsNotNone(hook_results, "CosmosList should be passed to the hook.")
            self.assertIsInstance(hook_results, list)  # CosmosList inherits from list
            self.assertEqual(len(hook_results), len(items_to_read))
            hook_read_ids = {item['id'] for item in hook_results}
            self.assertSetEqual(hook_read_ids, all_item_ids)

            # The hook gets its own snapshot and cannot modify the returned list.
            self.assertEqual(read_items_result, hook_results)
            self.assertIsNot(read_items_result, hook_results)

        finally:
            await self.key_database.delete_container(container_ref.id)  # control-plane

if __name__ == '__main__':
    unittest.main()
