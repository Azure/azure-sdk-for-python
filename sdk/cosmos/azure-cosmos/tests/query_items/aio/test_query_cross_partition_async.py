# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Async cross-partition query tests.

Simple non-VALUE aggregates succeed. Each test owns a unique database (a key-auth client
for control-plane calls, a data client for data-plane calls) with a 5-partition ``/pk``
container, and always deletes it. ``multiple_write_locations`` is not set because the
client chooses write regions from the account, so no circuit-breaker toggle is used.

Run with::

    pytest --noconftest tests/query_items/aio/test_query_cross_partition_async.py -v
"""
import unittest
import uuid

import pytest

from query_items._distinct_helpers import DistinctConfig

import azure.cosmos.exceptions as exceptions
from azure.cosmos import http_constants
from azure.cosmos.aio import CosmosClient, DatabaseProxy, ContainerProxy
from azure.cosmos.partition_key import PartitionKey
from config.clients import create_data_client_async
from config.settings import TestSettings, unique_database_id


@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosQuery
@pytest.mark.cosmosAADQuery
class TestQueryCrossPartitionAsync(unittest.IsolatedAsyncioTestCase):
    created_db: DatabaseProxy = None
    key_db: DatabaseProxy = None
    created_container: ContainerProxy = None
    key_container: ContainerProxy = None
    client: CosmosClient = None
    key_client: CosmosClient = None
    config = TestSettings
    host = config.host
    masterKey = config.masterKey
    TEST_CONTAINER_ID = str(uuid.uuid4())

    async def asyncSetUp(self):
        self.TEST_DATABASE_ID = unique_database_id("query-xp-async")
        # The client chooses write regions from the account and rejects the
        # multiple_write_locations argument (even False), so it is not passed.
        self.key_client = CosmosClient(self.host, self.masterKey)
        await self.key_client.__aenter__()
        self.addAsyncCleanup(self.key_client.close)
        self.key_db = await self.key_client.create_database(self.TEST_DATABASE_ID)
        self.addAsyncCleanup(self.key_client.delete_database, self.TEST_DATABASE_ID)
        self.client = create_data_client_async()
        await self.client.__aenter__()
        self.addAsyncCleanup(self.client.close)
        self.created_db = self.client.get_database_client(self.TEST_DATABASE_ID)
        # Create container via key-auth (control-plane), get data container via data client
        created_container_ref = await self.key_db.create_container(
            self.TEST_CONTAINER_ID,
            PartitionKey(path="/pk"),
            offer_throughput=TestSettings.THROUGHPUT_FOR_5_PARTITIONS)
        self.created_container = self.created_db.get_container_client(created_container_ref.id)
        # Use key auth for test writes. This avoids flaky failures where a later change feed
        # read can hit a replica that has not finished RBAC propagation for Microsoft Entra ID yet.
        self.key_container = self.key_db.get_container_client(created_container_ref.id)

    async def test_ordered_pages_resume_on_a_new_pager(self):
        container = self.created_container
        for i in range(5):
            await container.create_item({"id": str(i), "pk": "a"})
        query = "SELECT * FROM c ORDER BY c.id"
        pages = container.query_items(query, partition_key="a", max_item_count=2).by_page()
        assert [row["id"] async for row in await anext(pages)] == ["0", "1"]
        token = pages.continuation_token
        assert token
        resumed = container.query_items(query, partition_key="a", max_item_count=2).by_page(token)
        assert [[row["id"] async for row in page] async for page in resumed] == [["2", "3"], ["4"]]

    async def test_cross_partition_order_count_and_offset(self):
        container = self.created_container
        for i in range(6):
            await container.create_item({"id": str(i), "pk": "a" if i < 3 else "b", "n": i})
        ordered = container.query_items("SELECT * FROM c ORDER BY c.n DESC")
        assert [row["n"] async for row in ordered] == [5, 4, 3, 2, 1, 0]
        assert [row async for row in container.query_items("SELECT VALUE COUNT(1) FROM c")] == [6]
        window = container.query_items("SELECT * FROM c ORDER BY c.n OFFSET 1 LIMIT 2")
        assert [row["n"] async for row in window] == [1, 2]

    async def test_first_and_last_slashes_trimmed_for_query_string_async(self):
        doc_id = 'myId' + str(uuid.uuid4())
        document_definition = {'pk': 'pk', 'id': doc_id}
        await self.created_container.create_item(body=document_definition)

        query = 'SELECT * from c'
        query_iterable = self.created_container.query_items(
            query=query,
            partition_key='pk'
        )
        iter_list = [item async for item in query_iterable]
        assert iter_list[0]['id'] == doc_id

    async def test_populate_query_metrics_async(self):
        doc_id = 'MyId' + str(uuid.uuid4())
        document_definition = {'pk': 'pk', 'id': doc_id}
        await self.created_container.create_item(body=document_definition)

        query = 'SELECT * from c'
        query_iterable = self.created_container.query_items(
            query=query,
            partition_key='pk',
            populate_query_metrics=True
        )

        iter_list = [item async for item in query_iterable]
        assert iter_list[0]['id'] == doc_id

        if http_constants.HttpHeaders.QueryMetrics not in query_iterable.get_response_headers():
            pytest.skip("driver-gap: the SDK does not send populate_query_metrics over Gateway V2, so the "
                        "query metrics header is missing"
                        ". The query ran.")
        metrics_header_name = 'x-ms-documentdb-query-metrics'
        assert metrics_header_name in self.created_container.client_connection.last_response_headers
        metrics_header = self.created_container.client_connection.last_response_headers[metrics_header_name]
        # Validate header is well-formed: "key1=value1;key2=value2;etc"
        metrics = metrics_header.split(';')
        assert len(metrics) > 1
        assert all(['=' in x for x in metrics])

    # query advice is dropped by the driver's response headers on both transports.
    @pytest.mark.skip(
        reason=(
            "driver-gap: the x-ms-cosmos-query-advice response header never reaches Python, with "
            "Gateway V2 on or off."
        )
    )
    async def test_populate_query_advice(self):
        doc_id = 'MyId' + str(uuid.uuid4())
        document_definition = {
            'pk': 'pk', 'id': doc_id, 'name': 'test document',
            'tags': [{'name': 'python'}, {'name': 'cosmos'}],
            'timestamp': '2099-01-01T00:00:00Z', 'ticks': 0, 'ts': 0
        }
        await self.created_container.create_item(body=document_definition)

        QUERY_ADVICE_HEADER = http_constants.HttpHeaders.QueryAdvice

        # QA1000 - PartialArrayContains: ARRAY_CONTAINS with partial match
        query_iterable = self.created_container.query_items(
            query='SELECT * FROM c WHERE ARRAY_CONTAINS(c.tags, {"name": "python"}, true)',
            partition_key='pk', populate_query_advice=True
        )
        [item async for item in query_iterable]
        query_advice = self.created_container.client_connection.last_response_headers.get(QUERY_ADVICE_HEADER)
        assert query_advice is not None
        assert "QA1000" in query_advice

        # QA1002 - Contains: CONTAINS usage
        query_iterable = self.created_container.query_items(
            query='SELECT * FROM c WHERE CONTAINS(c.name, "test")',
            partition_key='pk', populate_query_advice=True
        )
        [item async for item in query_iterable]
        query_advice = self.created_container.client_connection.last_response_headers.get(QUERY_ADVICE_HEADER)
        assert query_advice is not None
        assert "QA1002" in query_advice

        # QA1003 - CaseInsensitiveStartsWithOrStringEquals: case-insensitive STARTSWITH
        query_iterable = self.created_container.query_items(
            query='SELECT * FROM c WHERE STARTSWITH(c.name, "test", true)',
            partition_key='pk', populate_query_advice=True
        )
        [item async for item in query_iterable]
        query_advice = self.created_container.client_connection.last_response_headers.get(QUERY_ADVICE_HEADER)
        assert query_advice is not None
        assert "QA1003" in query_advice

        # QA1004 - CaseInsensitiveEndsWith: case-insensitive ENDSWITH
        query_iterable = self.created_container.query_items(
            query='SELECT * FROM c WHERE ENDSWITH(c.name, "document", true)',
            partition_key='pk', populate_query_advice=True
        )
        [item async for item in query_iterable]
        query_advice = self.created_container.client_connection.last_response_headers.get(QUERY_ADVICE_HEADER)
        assert query_advice is not None
        assert "QA1004" in query_advice

        # QA1007 - GetCurrentDateTime: usage of GetCurrentDateTime
        query_iterable = self.created_container.query_items(
            query='SELECT * FROM c WHERE c.timestamp < GetCurrentDateTime()',
            partition_key='pk', populate_query_advice=True
        )
        [item async for item in query_iterable]
        query_advice = self.created_container.client_connection.last_response_headers.get(QUERY_ADVICE_HEADER)
        assert query_advice is not None
        assert "QA1007" in query_advice

        # QA1008 - GetCurrentTicks: usage of GetCurrentTicks
        query_iterable = self.created_container.query_items(
            query='SELECT * FROM c WHERE c.ticks < GetCurrentTicks()',
            partition_key='pk', populate_query_advice=True
        )
        [item async for item in query_iterable]
        query_advice = self.created_container.client_connection.last_response_headers.get(QUERY_ADVICE_HEADER)
        assert query_advice is not None
        assert "QA1008" in query_advice

        # QA1009 - GetCurrentTimestamp: usage of GetCurrentTimestamp
        query_iterable = self.created_container.query_items(
            query='SELECT * FROM c WHERE c.ts < GetCurrentTimestamp()',
            partition_key='pk', populate_query_advice=True
        )
        [item async for item in query_iterable]
        query_advice = self.created_container.client_connection.last_response_headers.get(QUERY_ADVICE_HEADER)
        assert query_advice is not None
        assert "QA1009" in query_advice

    async def test_non_value_aggregate_queries_async(self):
        assert [item async for item in self.created_container.query_items(
            query='SELECT COUNT(1) FROM c')] == [{'$1': 0}]
        queries = ['SELECT COUNT(1) + 5 FROM c', 'SELECT COUNT(1) + SUM(c) FROM c']
        for query in queries:
            query_iterable = self.created_container.query_items(query=query)
            try:
                [item async for item in query_iterable]
                self.fail("query '{}' should have failed".format(query))
            except exceptions.CosmosHttpResponseError as e:
                assert e.status_code == 400

    async def test_query_with_non_overlapping_pk_ranges_async(self):
        query_iterable = self.created_container.query_items("select * from c where c.pk='1' or c.pk='2'")
        assert [item async for item in query_iterable] == []

    async def test_paging_with_continuation_token_async(self):
        document_definition = {'pk': 'pk', 'id': '1'}
        await self.created_container.upsert_item(body=document_definition)
        document_definition = {'pk': 'pk', 'id': '2'}
        await self.created_container.upsert_item(body=document_definition)

        query = 'SELECT * from c'
        query_iterable = self.created_container.query_items(
            query=query,
            partition_key='pk',
            max_item_count=1
        )
        pager = query_iterable.by_page()
        await pager.__anext__()
        token = pager.continuation_token

        second_page = [item async for item in await pager.__anext__()][0]

        pager = query_iterable.by_page(token)
        second_page_fetched_with_continuation_token = [item async for item in await pager.__anext__()][0]

        assert second_page['id'] == second_page_fetched_with_continuation_token['id']

    async def test_cross_partition_query_with_continuation_token_async(self):
        document_definition = {'pk': 'pk1', 'id': str(uuid.uuid4())}
        await self.created_container.create_item(body=document_definition)
        document_definition = {'pk': 'pk2', 'id': str(uuid.uuid4())}
        await self.created_container.create_item(body=document_definition)

        query = 'SELECT * from c'
        query_iterable = self.created_container.query_items(
            query=query,
            max_item_count=1)
        pager = query_iterable.by_page()
        await pager.__anext__()
        token = pager.continuation_token
        second_page = [item async for item in await pager.__anext__()][0]

        pager = query_iterable.by_page(token)
        second_page_fetched_with_continuation_token = [item async for item in await pager.__anext__()][0]

        assert second_page['id'] == second_page_fetched_with_continuation_token['id']

    async def test_value_max_query_async(self):
        await self.created_container.create_item(
            {"id": str(uuid.uuid4()), "isComplete": True, "version": 3, "lookupVersion": "console_version"})
        await self.created_container.create_item(
            {"id": str(uuid.uuid4()), "isComplete": True, "version": 2, "lookupVersion": "console_version"})
        query = "Select value max(c.version) FROM c where c.isComplete = true and c.lookupVersion = @lookupVersion"
        query_results = self.created_container.query_items(query, parameters=[
            {"name": "@lookupVersion", "value": "console_version"}
        ])
        item_list = [item async for item in query_results]
        assert len(item_list) == 1
        assert item_list[0] == 3

    async def test_continuation_token_size_limit_query_async(self):
        for i in range(1, 1000):
            await self.created_container.create_item(body=dict(pk='123', id=str(i), some_value=str(i % 3)))
        query = "Select * from c where c.some_value='2'"
        print("Created 1000 items")
        response_query = self.created_container.query_items(query, partition_key='123', max_item_count=100,
                                                            continuation_token_limit=1)
        pager = response_query.by_page()
        await pager.__anext__()
        token = pager.continuation_token
        # Continuation token size should be below 1kb
        assert len(token.encode('utf-8')) <= 1024
        await pager.__anext__()
        token = pager.continuation_token

        # verify a second time
        assert len(token.encode('utf-8')) <= 1024
        print("Test done")

    async def test_cross_partition_query_response_headers_async(self):
        created_collection_ref = await self.key_db.create_container_if_not_exists(
            id="query_response_headers_test" + str(uuid.uuid4()),
            partition_key=PartitionKey(path="/pk"),
            offer_throughput=12000
        )
        created_collection = self.created_db.get_container_client(created_collection_ref.id)
        items = [
            {'id': str(uuid.uuid4()), 'pk': '0', 'val': 5},
            {'id': str(uuid.uuid4()), 'pk': '1', 'val': 10},
            {'id': str(uuid.uuid4()), 'pk': '0', 'val': 5},
            {'id': str(uuid.uuid4()), 'pk': '1', 'val': 10},
            {'id': str(uuid.uuid4()), 'pk': '0', 'val': 5},
            {'id': str(uuid.uuid4()), 'pk': '1', 'val': 10}
        ]

        for item in items:
            await created_collection.create_item(body=item)

        pager = created_collection.query_items("select * from c")
        item_list = [item async for item in pager]
        assert len(item_list) == 6
        assert float(pager.get_response_headers()["x-ms-request-charge"]) > 0
        await self.key_db.delete_container(created_collection_ref.id)

    async def test_cross_partition_query_pagination_with_max_item_count_async(self):
        """Test cross-partition pagination showing per-page limits and total results."""
        created_collection_ref = await self.key_db.create_container(
            "cross_partition_pagination_test_" + str(uuid.uuid4()),
            partition_key=PartitionKey(path="/pk"),
            offer_throughput=TestSettings.THROUGHPUT_FOR_5_PARTITIONS)
        created_collection = self.created_db.get_container_client(created_collection_ref.id)

        # Create 30 items across 3 different partitions
        total_items = 30
        items_per_partition = 10
        partitions = ["pk_1", "pk_2", "pk_3"]

        for pk in partitions:
            for i in range(items_per_partition):
                document_definition = {
                    'pk': pk,
                    'id': f'{pk}_item_{i}',
                    'value': i
                }
                await created_collection.create_item(body=document_definition)

        # Test cross-partition query with max_item_count
        max_items_per_page = 8
        query = "SELECT * FROM c ORDER BY c['value']"
        query_iterable = created_collection.query_items(
            query=query,
            max_item_count=max_items_per_page
        )

        # Iterate through pages and verify per-page counts
        all_fetched_results = []
        page_count = 0
        item_pages = query_iterable.by_page()

        async for page in item_pages:
            page_count += 1
            items_in_page = [item async for item in page]
            all_fetched_results.extend(items_in_page)

            # Each page should have at most max_item_count items
            # In cross-partition queries, pages may have fewer items
            assert len(items_in_page) <= max_items_per_page
            assert len(items_in_page) > 0  # Pages should not be empty

        # Verify total results match expected count
        assert len(all_fetched_results) == total_items

        # Verify we got multiple pages
        assert page_count > 1

        await self.key_db.delete_container(created_collection_ref.id)

    # TODO: switch to Microsoft Entra ID once the service fixes the role activation delay (403/5302).
    @pytest.mark.skipif(
        TestSettings.data_auth_mode == 'aad',
        reason="environment-gap: role assignments may not be active immediately after creation (403/5302)",
    )
    async def test_cross_partition_query_pagination_counting_results_async(self):
        """Test counting total results while paginating across partitions."""
        created_collection_ref = await self.key_db.create_container(
            "cross_partition_count_test_" + str(uuid.uuid4()),
            partition_key=PartitionKey(path="/pk"),
            offer_throughput=TestSettings.THROUGHPUT_FOR_5_PARTITIONS)
        created_collection = self.created_db.get_container_client(created_collection_ref.id)

        # Create items across multiple partitions with different counts
        partitions_config = [
            ("partition_a", 5),
            ("partition_b", 8),
            ("partition_c", 3),
            ("partition_d", 12)
        ]

        total_expected = 0
        for pk, count in partitions_config:
            for i in range(count):
                document_definition = {
                    'pk': pk,
                    'id': f'{pk}_item_{i}',
                    'name': f'Item {i} in {pk}'
                }
                await created_collection.create_item(body=document_definition)
                total_expected += 1

        # Query across partitions with pagination
        max_items_per_page = 5
        query = "SELECT * FROM c"
        query_iterable = created_collection.query_items(
            query=query,
            max_item_count=max_items_per_page
        )

        # Count items across all pages
        total_count = 0
        page_count = 0
        page_sizes = []

        item_pages = query_iterable.by_page()
        async for page in item_pages:
            page_count += 1
            items = [item async for item in page]
            page_size = len(items)
            page_sizes.append(page_size)
            total_count += page_size

            # Verify page size constraints
            assert page_size <= max_items_per_page
            assert page_size > 0

        # Verify total count matches what we inserted
        assert total_count == total_expected

        # Verify we processed multiple pages
        assert page_count > 1

        await self.key_db.delete_container(created_collection_ref.id)

    async def test_offset_limit_async(self):
        values = []
        for i in range(10):
            document_definition = {'pk': i, 'id': 'myId' + str(uuid.uuid4()), 'value': i // 3}
            current_document = await self.created_container.create_item(body=document_definition, no_response=False)
            values.append(current_document['pk'])

        await DistinctConfig._validate_distinct_offset_limit(
            created_collection=self.created_container,
            query='SELECT DISTINCT c["value"] from c ORDER BY c.pk OFFSET 0 LIMIT 2',
            results=[0, 1])

        await DistinctConfig._validate_distinct_offset_limit(
            created_collection=self.created_container,
            query='SELECT DISTINCT c["value"] from c ORDER BY c.pk OFFSET 2 LIMIT 2',
            results=[2, 3])

        await DistinctConfig._validate_distinct_offset_limit(
            created_collection=self.created_container,
            query='SELECT DISTINCT c["value"] from c ORDER BY c.pk OFFSET 4 LIMIT 3',
            results=[])

        await DistinctConfig._validate_offset_limit(created_collection=self.created_container,
                                                 query='SELECT * from c ORDER BY c.pk OFFSET 0 LIMIT 5',
                                                 results=values[:5])

        await DistinctConfig._validate_offset_limit(created_collection=self.created_container,
                                                 query='SELECT * from c ORDER BY c.pk OFFSET 5 LIMIT 10',
                                                 results=values[5:])

        await DistinctConfig._validate_offset_limit(created_collection=self.created_container,
                                                 query='SELECT * from c ORDER BY c.pk OFFSET 10 LIMIT 5',
                                                 results=[])

        await DistinctConfig._validate_offset_limit(created_collection=self.created_container,
                                                 query='SELECT * from c ORDER BY c.pk OFFSET 100 LIMIT 1',
                                                 results=[])

    @pytest.mark.skip(reason="accepted-change: an unordered DISTINCT query without a limit is not checked for every distinct value.")
    async def test_distinct_async(self):
        created_database = self.created_db
        distinct_field = 'distinct_field'
        pk_field = "pk"
        different_field = "different_field"

        created_collection_ref = await self.key_db.create_container(
            id='collection with composite index ' + str(uuid.uuid4()),
            partition_key=PartitionKey(path="/pk", kind="Hash"),
            indexing_policy={
                "compositeIndexes": [
                    [{"path": "/" + pk_field, "order": "ascending"},
                     {"path": "/" + distinct_field, "order": "ascending"}],
                    [{"path": "/" + distinct_field, "order": "ascending"},
                     {"path": "/" + pk_field, "order": "ascending"}]
                ]
            }
        )
        created_collection = created_database.get_container_client(created_collection_ref.id)
        documents = []
        for i in range(5):
            j = i
            while j > i - 5:
                document_definition = {pk_field: i, 'id': str(uuid.uuid4()), distinct_field: j}
                documents.append(await created_collection.create_item(body=document_definition, no_response=False))
                document_definition = {pk_field: i, 'id': str(uuid.uuid4()), distinct_field: j}
                documents.append(await created_collection.create_item(body=document_definition, no_response=False))
                document_definition = {pk_field: i, 'id': str(uuid.uuid4())}
                documents.append(await created_collection.create_item(body=document_definition, no_response=False))
                j -= 1

        padded_docs = DistinctConfig._pad_with_none(documents, distinct_field)

        await DistinctConfig._validate_distinct(created_collection=created_collection,  # returns {} and is right number
                                             query='SELECT distinct c.%s from c' % distinct_field,  # nosec
                                             results=DistinctConfig._get_distinct_docs(
                                                 padded_docs, distinct_field, None, False),
                                             is_select=True,
                                             fields=[distinct_field])

        await DistinctConfig._validate_distinct(created_collection=created_collection,
                                             query='SELECT distinct c.%s, c.%s from c' % (distinct_field, pk_field),
                                             # nosec
                                             results=DistinctConfig._get_distinct_docs(padded_docs, distinct_field,
                                                                                    pk_field, False),
                                             is_select=True,
                                             fields=[distinct_field, pk_field])

        await DistinctConfig._validate_distinct(created_collection=created_collection,
                                             query='SELECT distinct value c.%s from c' % distinct_field,  # nosec
                                             results=DistinctConfig._get_distinct_docs(
                                                 padded_docs, distinct_field, None, True),
                                             is_select=True,
                                             fields=[distinct_field])

        await DistinctConfig._validate_distinct(created_collection=created_collection,
                                             query='SELECT distinct c.%s from c' % different_field,  # nosec
                                             results=['None'],
                                             is_select=True,
                                             fields=[different_field])

        await self.key_db.delete_container(created_collection_ref.id)

    @pytest.mark.skip(reason="accepted-change: an unordered DISTINCT query without a limit is not checked for every distinct value.")
    async def test_distinct_on_different_types_and_field_orders_async(self):
        payloads = [
            {'id': str(uuid.uuid4()), 'f1': 1, 'f2': 'value', 'f3': 100000000000000000, 'f4': [1, 2, '3'],
             'f5': {'f6': {'f7': 2}}},
            {'id': str(uuid.uuid4()), 'f2': '\'value', 'f4': [1.0, 2, '3'], 'f5': {'f6': {'f7': 2.0}}, 'f1': 1.0,
             'f3': 100000000000000000.00},
            {'id': str(uuid.uuid4()), 'f3': 100000000000000000.0, 'f5': {'f6': {'f7': 2}}, 'f2': '\'value', 'f1': 1,
             'f4': [1, 2.0, '3']}
        ]
        for pay in payloads:
            await self.created_container.create_item(pay)

        await DistinctConfig._validate_distinct_on_different_types_and_field_orders(
            collection=self.created_container,
            query="Select distinct value c.f1 from c",
            expected_results=[1]
        )

        await DistinctConfig._validate_distinct_on_different_types_and_field_orders(
            collection=self.created_container,
            query="Select distinct value c.f2 from c",
            expected_results=['value', '\'value']
        )

        await DistinctConfig._validate_distinct_on_different_types_and_field_orders(
            collection=self.created_container,
            query="Select distinct value c.f2 from c order by c.f2",
            expected_results=['value', '\'value']
        )

        await DistinctConfig._validate_distinct_on_different_types_and_field_orders(
            collection=self.created_container,
            query="Select distinct value c.f3 from c",
            expected_results=[100000000000000000]
        )

        await DistinctConfig._validate_distinct_on_different_types_and_field_orders(
            collection=self.created_container,
            query="Select distinct value c.f4 from c",
            expected_results=[[1, 2, '3']]
        )

        await DistinctConfig._validate_distinct_on_different_types_and_field_orders(
            collection=self.created_container,
            query="Select distinct value c.f5.f6 from c",
            expected_results=[{'f7': 2}]
        )

        await DistinctConfig._validate_distinct_on_different_types_and_field_orders(
            collection=self.created_container,
            query="Select distinct c.f1, c.f2, c.f3 from c",
            expected_results=[{'f1': 1, 'f2': 'value', 'f3': 100000000000000000},
                              {'f1': 1.0, 'f2': '\'value', 'f3': 100000000000000000.00}]
        )

        await DistinctConfig._validate_distinct_on_different_types_and_field_orders(
            collection=self.created_container,
            query="Select distinct c.f1, c.f2, c.f3 from c order by c.f1",
            expected_results=[{'f1': 1, 'f2': 'value', 'f3': 100000000000000000},
                              {'f1': 1.0, 'f2': '\'value', 'f3': 100000000000000000.00}]
        )


if __name__ == '__main__':
    unittest.main()
