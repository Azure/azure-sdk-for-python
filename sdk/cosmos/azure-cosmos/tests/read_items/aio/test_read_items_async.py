# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Async ``read_items`` contract tests.

Self-contained: a key client builds its own database + container in ``asyncSetUp`` and deletes
them afterwards; methods that need a different partition-key shape build (and delete) their
own container through the key client. Items are written and read through the data client,
which uses Microsoft Entra ID when the tests run with it.

These pin the customer-facing contract of ``read_items`` -- missing items omitted,
single vs multi item, different / hierarchical partition keys, the aggregated
request-charge header, and repeated selections.

Injected faults (429/410 recovery, errors, later-page failures, timeouts and
cancellation) are covered in ``test_read_items_paging_and_faults.py`` and
``test_fault_recovery.py``.

Run with::

    pytest --import-mode=importlib tests/read_items/aio/test_read_items_async.py -v
"""
import unittest
import uuid

import pytest

from azure.cosmos import PartitionKey
from config.clients import create_data_client_async, create_setup_client_async


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
class TestReadItemsAsync(unittest.IsolatedAsyncioTestCase):
    """Async twin of TestReadItems: read_items on an async client, checking
    the same customer-visible contract (which items come back,
    and the aggregated request-charge header)."""

    async def asyncSetUp(self):
        # The key client owns the database and containers; the data client
        # (Microsoft Entra ID when the tests run with it) writes and reads items.
        # No operation timeout on setup: creating a container in a new
        # database can take longer than 20 seconds on a live account.
        self.key_client = create_setup_client_async()
        await self.key_client.__aenter__()
        self.addAsyncCleanup(self.key_client.close)
        self.client = create_data_client_async(timeout=20)
        await self.client.__aenter__()
        self.addAsyncCleanup(self.client.close)
        self._db_id = "read_items_async_" + uuid.uuid4().hex[:8]
        self.key_database = await self.key_client.create_database(self._db_id)
        self.addAsyncCleanup(self.key_client.delete_database, self._db_id)
        self.database = self.client.get_database_client(self._db_id)
        self._container_id = "read_items_container_" + str(uuid.uuid4())
        container_ref = await self.key_database.create_container(
            id=self._container_id,
            partition_key=PartitionKey(path="/id"),
        )
        self.container = self.database.get_container_client(container_ref.id)

    async def _create_records_for_read_items(self, container, count, id_prefix="item"):
        # Seed `count` items and return the (id, pk) pairs to read back plus the
        # ids alone; the container is keyed on /id, so each id doubles as its own pk.
        items_to_read = []
        item_ids = []
        for i in range(count):
            doc_id = f"{id_prefix}_{i}_{uuid.uuid4()}"
            item_ids.append(doc_id)
            items_to_read.append((doc_id, doc_id))
            await container.create_item({'id': doc_id, 'data': i})
        return items_to_read, item_ids

    async def test_read_items_single_item_async(self):
        """One (id, pk) pair in the batch -> read_items returns exactly that one item."""
        items_to_read, item_ids = await self._create_records_for_read_items(self.container, 1)
        read_items = await self.container.read_items(items=items_to_read)
        self.assertEqual(len(read_items), 1)
        self.assertEqual(read_items[0]['id'], item_ids[0])

    async def test_read_items_with_missing_items_async(self):
        """A batch mixing real and non-existent ids -> only the real items come back; missing ids are omitted, not errors."""
        items_to_read, _ = await self._create_records_for_read_items(self.container, 3, "existing_item")
        items_to_read.append(("non_existent_item1" + str(uuid.uuid4()), "non_existent_pk1"))
        items_to_read.append(("non_existent_item2" + str(uuid.uuid4()), "non_existent_pk2"))
        read_items = await self.container.read_items(items=items_to_read)
        self.assertEqual(len(read_items), 3)
        returned_ids = {item['id'] for item in read_items}
        expected_ids = {item_tuple[0] for item_tuple in items_to_read if "existing" in item_tuple[0]}
        self.assertSetEqual(returned_ids, expected_ids)

    async def test_read_items_different_partition_key_async(self):
        """Partition key on its own path (/pk, not /id) -> read_items still finds every requested item."""
        container_id = 'read_items_pk_container_' + str(uuid.uuid4())
        await self.key_database.create_container(id=container_id, partition_key=PartitionKey(path="/pk"))
        container_pk = self.database.get_container_client(container_id)
        try:
            items_to_read = []
            item_ids = []
            for i in range(5):
                doc_id = f"item{i}_{uuid.uuid4()}"
                pk_value = f"pk_{i}"
                item_ids.append(doc_id)
                await container_pk.create_item({'id': doc_id, 'pk': pk_value, 'data': i})
                items_to_read.append((doc_id, pk_value))
            read_items = await container_pk.read_items(items=items_to_read)
            self.assertEqual(len(read_items), len(item_ids))
            read_ids = {item['id'] for item in read_items}
            self.assertSetEqual(read_ids, set(item_ids))
        finally:
            await self.key_database.delete_container(container_id)

    async def test_read_items_fails_with_incomplete_hierarchical_pk_async(self):
        """A hierarchical partition key with too few components makes read_items raise ValueError."""
        container_id = 'read_items_hpk_incomplete_container_' + str(uuid.uuid4())
        await self.key_database.create_container(
            id=container_id,
            partition_key=PartitionKey(path=["/tenantId", "/userId"], kind="MultiHash"),
        )
        container_hpk = self.database.get_container_client(container_id)
        try:
            items_to_read = []
            doc_id = f"item_valid_{uuid.uuid4()}"
            tenant_id = "tenant1"
            user_id = "user1"
            await container_hpk.create_item({'id': doc_id, 'tenantId': tenant_id, 'userId': user_id})
            items_to_read.append((doc_id, [tenant_id, user_id]))
            incomplete_pk_item_id = f"item_incomplete_{uuid.uuid4()}"
            items_to_read.append((incomplete_pk_item_id, ["tenant_only"]))
            with self.assertRaises(ValueError) as context:
                await container_hpk.read_items(items=items_to_read)
            self.assertIn("read_items requires every component of the container's partition key",
                          str(context.exception))
        finally:
            await self.key_database.delete_container(container_id)

    async def test_read_items_hierarchical_partition_key_async(self):
        """Two-level (tenantId, userId) partition key -> read_items returns every requested item."""
        container_id = 'read_hpk_container_' + str(uuid.uuid4())
        await self.key_database.create_container(
            id=container_id,
            partition_key=PartitionKey(path=["/tenantId", "/userId"], kind="MultiHash"),
        )
        container_hpk = self.database.get_container_client(container_id)
        try:
            items_to_read = []
            item_ids = []
            for i in range(3):
                doc_id = f"item{i}_{uuid.uuid4()}"
                tenant_id = f"tenant{i % 2}"
                user_id = f"user{i}"
                item_ids.append(doc_id)
                await container_hpk.create_item({'id': doc_id, 'tenantId': tenant_id, 'userId': user_id, 'data': i})
                items_to_read.append((doc_id, [tenant_id, user_id]))
            read_items = await container_hpk.read_items(items=items_to_read)
            self.assertEqual(len(read_items), len(item_ids))
            read_ids = {item['id'] for item in read_items}
            self.assertSetEqual(read_ids, set(item_ids))
        finally:
            await self.key_database.delete_container(container_id)

    async def test_read_items_with_no_results_preserve_headers_async(self):
        """All ids non-existent -> an empty result, but the aggregated x-ms-request-charge header is still present and non-zero."""
        items_to_read = [
            ("non_existent_item_1_" + str(uuid.uuid4()), "non_existent_pk_1"),
            ("non_existent_item_2_" + str(uuid.uuid4()), "non_existent_pk_2"),
        ]
        read_items = await self.container.read_items(items=items_to_read)
        headers = read_items.get_response_headers()
        self.assertEqual(len(read_items), 0)
        self.assertListEqual(list(headers.keys()), ['x-ms-request-charge'])
        self.assertGreater(float(headers.get('x-ms-request-charge')), 0)

    async def test_headers_being_returned_on_success_async(self):
        """Success exposes only the total request charge."""
        items_to_read, item_ids = await self._create_records_for_read_items(self.container, 5)
        read_items = await self.container.read_items(items=items_to_read)
        headers = read_items.get_response_headers()
        self.assertEqual(len(read_items), len(item_ids))
        self.assertIsNotNone(headers)
        self.assertListEqual(list(headers.keys()), ['x-ms-request-charge'])
        self.assertGreater(float(headers.get('x-ms-request-charge')), 0)

    async def test_read_items_repeated_pairs_async(self):
        """Repeated selections do not duplicate results."""
        container_id = 'read_order_zip_container_' + str(uuid.uuid4())
        await self.key_database.create_container(id=container_id, partition_key=PartitionKey(path="/pk"))
        container_pk = self.database.get_container_client(container_id)
        try:
            all_items = []
            for i in range(30):
                doc_id = f"zip_item_{i}_{uuid.uuid4()}"
                pk_value = f"pk_{i % 5}"
                await container_pk.create_item({'id': doc_id, 'pk': pk_value, 'order_value': i})
                all_items.append((doc_id, pk_value))
            read_items = await container_pk.read_items(items=all_items + all_items[:5])
            self.assertCountEqual([(row["id"], row["pk"]) for row in read_items], all_items)
        finally:
            await self.key_database.delete_container(container_id)

    async def test_read_items_large_count_async(self):
        """Tests read_items with a large number of items."""
        items_to_read, item_ids = await self._create_records_for_read_items(self.container, 3100)

        read_items = await self.container.read_items(items=items_to_read)

        self.assertEqual(len(read_items), len(item_ids))
        read_ids = {item['id'] for item in read_items}
        self.assertSetEqual(read_ids, set(item_ids))

    async def test_read_items_scrambled_selection_async(self):
        """All selected pairs are returned across partitions, regardless of input order."""
        # control-plane container creation
        container_ref = await self.key_database.create_container(
            id='read_order_container_' + str(uuid.uuid4()),
            partition_key=PartitionKey(path="/pk")
        )
        container_pk = self.database.get_container_client(container_ref.id)

        try:
            # Create items with varied partition keys to ensure cross-partition queries
            all_items = []

            # Create items with alternating partition keys to ensure they span partitions
            for i in range(50):
                doc_id = f"order_item_{i}_{uuid.uuid4()}"
                # Use different partition keys to ensure items are spread across partitions
                pk_value = f"pk_{i % 5}"

                # Create the item in the container
                await container_pk.create_item({'id': doc_id, 'pk': pk_value, 'order_value': i})
                all_items.append((doc_id, pk_value))

            scrambled_items = all_items[25:] + all_items[:25]
            read_items = await container_pk.read_items(items=scrambled_items)
            self.assertCountEqual([(row["id"], row["pk"]) for row in read_items], all_items)
        finally:
            # Clean up
            await self.key_database.delete_container(container_ref.id)  # control-plane

    async def test_read_after_container_recreation_async(self):
        """Tests read_items after a container is deleted and recreated with a different configuration."""
        container_id = self._container_id
        initial_items_to_read, initial_item_ids = await self._create_records_for_read_items(self.container, 3,
                                                                                             "initial")

        read_items_before = await self.container.read_items(items=initial_items_to_read)
        self.assertEqual(len(read_items_before), len(initial_item_ids))

        await self.key_database.delete_container(container_id)  # control-plane

        # Recreate the container with a different partition key and throughput
        # control-plane container creation
        writer = await self.key_database.create_container(
            id=container_id,
            partition_key=PartitionKey(path="/pk"),
            offer_throughput=10100
        )
        # Seed with an explicit key; only the read is under test after recreation.
        new_items_to_read, new_item_ids = [], []
        for i in range(5):
            doc_id, pk_value = f"new_item_{i}_{uuid.uuid4()}", "new_pk"
            saved = await writer.execute_item_batch([("create", ({"id": doc_id, "pk": pk_value},))], pk_value)
            new_items_to_read.append((doc_id, pk_value))
            new_item_ids.append(doc_id)

        read_items_after = await self.container.read_items(
            items=new_items_to_read, session_token=saved.get_response_headers()["x-ms-session-token"])
        self.assertEqual(len(read_items_after), len(new_item_ids))
        read_ids = {item['id'] for item in read_items_after}
        self.assertSetEqual(read_ids, set(new_item_ids))
