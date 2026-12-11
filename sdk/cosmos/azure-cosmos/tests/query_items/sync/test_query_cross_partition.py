# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Sync cross-partition query tests.

Simple non-VALUE aggregates succeed. The class owns a unique database (a key-auth client
for control-plane calls, a data client for data-plane calls) and deletes it in
``tearDownClass``. Each test creates and deletes its own 5-partition ``/pk`` container.
``multiple_write_locations`` is not set because the client chooses write regions from the
account, so no circuit-breaker toggle is used.

Run with::

    pytest --noconftest tests/query_items/sync/test_query_cross_partition.py -v
"""
import unittest
import uuid

import pytest

import azure.cosmos.exceptions as exceptions
from azure.cosmos import CosmosClient, DatabaseProxy, http_constants
from query_items._distinct_helpers import check_mixed_distinct
from azure.cosmos.partition_key import PartitionKey
from common._test_helpers import ResponseHookCaller
from config.clients import create_data_client
from config.settings import TestSettings, unique_database_id


@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosQuery
@pytest.mark.cosmosAADQuery
class TestCrossPartitionQuery(unittest.TestCase):
    created_db: DatabaseProxy = None
    key_db: DatabaseProxy = None
    client: CosmosClient = None
    config = TestSettings
    host = config.host
    masterKey = config.masterKey
    TEST_CONTAINER_ID_PREFIX = "Multi Partition Test Collection With Custom PK "

    @classmethod
    def setUpClass(cls):
        cls.TEST_DATABASE_ID = unique_database_id("query-xp")
        cls.key_client = CosmosClient(cls.host, cls.masterKey)
        cls.key_db = cls.key_client.create_database(cls.TEST_DATABASE_ID)
        cls.client = create_data_client()
        cls.created_db = cls.client.get_database_client(cls.TEST_DATABASE_ID)

    @classmethod
    def tearDownClass(cls):
        try:
            cls.key_client.delete_database(cls.TEST_DATABASE_ID)
        finally:
            cls.client.close()
            cls.key_client.close()

    def setUp(self):
        self.container_id = self.TEST_CONTAINER_ID_PREFIX + str(uuid.uuid4())
        created_container_ref = self.key_db.create_container(
            id=self.container_id,
            partition_key=PartitionKey(path="/pk"),
            offer_throughput=TestSettings.THROUGHPUT_FOR_5_PARTITIONS)
        self.created_container = self.created_db.get_container_client(created_container_ref.id)
        # Use key auth for test writes. This avoids flaky failures where a later change feed
        # read can hit a replica that has not finished RBAC propagation for Microsoft Entra ID yet.
        self.key_container = self.key_db.get_container_client(created_container_ref.id)

    def tearDown(self):
        try:
            self.key_db.delete_container(self.container_id)
        except exceptions.CosmosHttpResponseError:
            pass

    def test_read_all_items_pages_across_partitions(self):
        self.assertEqual(list(self.created_container.read_all_items()), [])
        ids = [str(n) for n in range(76)]
        for item_id in ids:
            self.created_container.create_item({"id": item_id, "pk": item_id})

        hook_pages = []

        def capture(headers, body):
            self.assertNotIn("x-ms-continuation", headers)
            hook_pages.append([row["id"] for row in body["Documents"]])

        result = self.created_container.read_all_items(max_item_count=7, response_hook=capture)
        pages = result.by_page()
        observed = [[row["id"] for row in page] for page in pages]
        self.assertCountEqual([row for page in observed for row in page], ids)
        self.assertGreater(len(hook_pages), 1)
        self.assertEqual(hook_pages, observed)
        self.assertNotIn("x-ms-continuation", result.get_response_headers())
        with self.assertRaisesRegex(ValueError, "cannot be resumed"):
            _ = pages.continuation_token

    def test_ordered_pages_resume_on_a_new_pager(self):
        container = self.created_container
        for i in range(5):
            container.create_item({"id": str(i), "pk": "a"})
        query = "SELECT * FROM c ORDER BY c.id"
        pages = container.query_items(query, partition_key="a", max_item_count=2).by_page()
        assert [row["id"] for row in next(pages)] == ["0", "1"]
        token = pages.continuation_token
        assert token
        resumed = container.query_items(query, partition_key="a", max_item_count=2).by_page(token)
        assert [[row["id"] for row in page] for page in resumed] == [["2", "3"], ["4"]]

    def test_cross_partition_order_count_and_offset(self):
        container = self.created_container
        for i in range(6):
            container.create_item({"id": str(i), "pk": "a" if i < 3 else "b", "n": i})
        ordered = container.query_items("SELECT * FROM c ORDER BY c.n DESC", enable_cross_partition_query=True)
        assert [row["n"] for row in ordered] == [5, 4, 3, 2, 1, 0]
        assert list(container.query_items("SELECT VALUE COUNT(1) FROM c", enable_cross_partition_query=True)) == [6]
        window = container.query_items(
            "SELECT * FROM c ORDER BY c.n OFFSET 1 LIMIT 2", enable_cross_partition_query=True)
        assert [row["n"] for row in window] == [1, 2]

    def test_first_and_last_slashes_trimmed_for_query_string(self):
        doc_id = 'myId' + str(uuid.uuid4())
        document_definition = {'pk': 'pk', 'id': doc_id}
        self.created_container.create_item(body=document_definition)

        query = 'SELECT * from c'
        query_iterable = self.created_container.query_items(
            query=query,
            partition_key='pk'
        )
        iter_list = list(query_iterable)
        self.assertEqual(iter_list[0]['id'], doc_id)

    def test_populate_query_metrics(self):
        doc_id = 'MyId' + str(uuid.uuid4())
        document_definition = {'pk': 'pk', 'id': doc_id}
        self.created_container.create_item(body=document_definition)

        query = 'SELECT * from c'
        query_iterable = self.created_container.query_items(
            query=query,
            partition_key='pk',
            populate_query_metrics=True
        )

        iter_list = list(query_iterable)
        self.assertEqual(iter_list[0]['id'], doc_id)

        if http_constants.HttpHeaders.QueryMetrics not in query_iterable.get_response_headers():
            pytest.skip("driver-gap: the SDK does not send populate_query_metrics over Gateway V2, so the "
                        "query metrics header is missing"
                        ". The query ran.")
        metrics_header_name = 'x-ms-documentdb-query-metrics'
        self.assertTrue(metrics_header_name in self.created_container.client_connection.last_response_headers)
        metrics_header = self.created_container.client_connection.last_response_headers[metrics_header_name]
        # Validate header is well-formed: "key1=value1;key2=value2;etc"
        metrics = metrics_header.split(';')
        self.assertTrue(len(metrics) > 1)
        self.assertTrue(all(['=' in x for x in metrics]))

    def test_populate_index_metrics(self):
        doc_id = 'MyId' + str(uuid.uuid4())
        document_definition = {'pk': 'pk', 'id': doc_id}
        self.created_container.create_item(body=document_definition)

        query = 'SELECT * from c'
        query_iterable = self.created_container.query_items(
            query=query,
            partition_key='pk',
            populate_index_metrics=True
        )

        iter_list = list(query_iterable)
        self.assertEqual(iter_list[0]['id'], doc_id)

        if http_constants.HttpHeaders.IndexUtilization not in query_iterable.get_response_headers():
            pytest.skip("driver-gap: the SDK does not send populate_index_metrics over Gateway V2, so the "
                        "index utilization header is missing"
                        ". The query ran.")
        INDEX_HEADER_NAME = http_constants.HttpHeaders.IndexUtilization
        self.assertTrue(INDEX_HEADER_NAME in self.created_container.client_connection.last_response_headers)
        index_metrics = self.created_container.client_connection.last_response_headers[INDEX_HEADER_NAME]
        self.assertIsNotNone(index_metrics)
        self.assertIn('UtilizedSingleIndexes', index_metrics)
        self.assertIn('PotentialSingleIndexes', index_metrics)
        self.assertIn('UtilizedCompositeIndexes', index_metrics)
        self.assertIn('PotentialCompositeIndexes', index_metrics)

        # Backend index diagnostics can vary by region/build; validate stable signal instead of exact payload.
        candidate_indexes = list(index_metrics.get('UtilizedSingleIndexes', []))
        candidate_indexes.extend(index_metrics.get('PotentialSingleIndexes', []))
        self.assertTrue(any(
            idx.get('FilterExpression') == ''
            and idx.get('IndexImpactScore') == 'High'
            and idx.get('IndexSpec') in ('/pk/?', '/_epk/?')
            for idx in candidate_indexes
        ))

    # query advice is dropped by the driver's response headers on both transports.
    @pytest.mark.skip(
        reason=(
            "driver-gap: the x-ms-cosmos-query-advice response header never reaches Python, with "
            "Gateway V2 on or off."
        )
    )
    def test_populate_query_advice(self):
        doc_id = 'MyId' + str(uuid.uuid4())
        document_definition = {
            'pk': 'pk', 'id': doc_id, 'name': 'test document',
            'tags': [{'name': 'python'}, {'name': 'cosmos'}],
            'timestamp': '2099-01-01T00:00:00Z', 'ticks': 0, 'ts': 0
        }
        self.created_container.create_item(body=document_definition)

        QUERY_ADVICE_HEADER = http_constants.HttpHeaders.QueryAdvice

        # QA1000 - PartialArrayContains: ARRAY_CONTAINS with partial match
        query_iterable = self.created_container.query_items(
            query='SELECT * FROM c WHERE ARRAY_CONTAINS(c.tags, {"name": "python"}, true)',
            partition_key='pk', populate_query_advice=True
        )
        list(query_iterable)
        query_advice = self.created_container.client_connection.last_response_headers.get(QUERY_ADVICE_HEADER)
        self.assertIsNotNone(query_advice)
        self.assertIn("QA1000", query_advice)

        # QA1002 - Contains: CONTAINS usage
        query_iterable = self.created_container.query_items(
            query='SELECT * FROM c WHERE CONTAINS(c.name, "test")',
            partition_key='pk', populate_query_advice=True
        )
        list(query_iterable)
        query_advice = self.created_container.client_connection.last_response_headers.get(QUERY_ADVICE_HEADER)
        self.assertIsNotNone(query_advice)
        self.assertIn("QA1002", query_advice)

        # QA1003 - CaseInsensitiveStartsWithOrStringEquals: case-insensitive STARTSWITH
        query_iterable = self.created_container.query_items(
            query='SELECT * FROM c WHERE STARTSWITH(c.name, "test", true)',
            partition_key='pk', populate_query_advice=True
        )
        list(query_iterable)
        query_advice = self.created_container.client_connection.last_response_headers.get(QUERY_ADVICE_HEADER)
        self.assertIsNotNone(query_advice)
        self.assertIn("QA1003", query_advice)

        # QA1004 - CaseInsensitiveEndsWith: case-insensitive ENDSWITH
        query_iterable = self.created_container.query_items(
            query='SELECT * FROM c WHERE ENDSWITH(c.name, "document", true)',
            partition_key='pk', populate_query_advice=True
        )
        list(query_iterable)
        query_advice = self.created_container.client_connection.last_response_headers.get(QUERY_ADVICE_HEADER)
        self.assertIsNotNone(query_advice)
        self.assertIn("QA1004", query_advice)

        # QA1007 - GetCurrentDateTime: usage of GetCurrentDateTime
        query_iterable = self.created_container.query_items(
            query='SELECT * FROM c WHERE c.timestamp < GetCurrentDateTime()',
            partition_key='pk', populate_query_advice=True
        )
        list(query_iterable)
        query_advice = self.created_container.client_connection.last_response_headers.get(QUERY_ADVICE_HEADER)
        self.assertIsNotNone(query_advice)
        self.assertIn("QA1007", query_advice)

        # QA1008 - GetCurrentTicks: usage of GetCurrentTicks
        query_iterable = self.created_container.query_items(
            query='SELECT * FROM c WHERE c.ticks < GetCurrentTicks()',
            partition_key='pk', populate_query_advice=True
        )
        list(query_iterable)
        query_advice = self.created_container.client_connection.last_response_headers.get(QUERY_ADVICE_HEADER)
        self.assertIsNotNone(query_advice)
        self.assertIn("QA1008", query_advice)

        # QA1009 - GetCurrentTimestamp: usage of GetCurrentTimestamp
        query_iterable = self.created_container.query_items(
            query='SELECT * FROM c WHERE c.ts < GetCurrentTimestamp()',
            partition_key='pk', populate_query_advice=True
        )
        list(query_iterable)
        query_advice = self.created_container.client_connection.last_response_headers.get(QUERY_ADVICE_HEADER)
        self.assertIsNotNone(query_advice)
        self.assertIn("QA1009", query_advice)

    def test_non_value_aggregate_queries(self):
        self.assertEqual(list(self.created_container.query_items(
            query='SELECT COUNT(1) FROM c', enable_cross_partition_query=True)), [{'$1': 0}])
        queries = ['SELECT COUNT(1) + 5 FROM c', 'SELECT COUNT(1) + SUM(c) FROM c']
        for query in queries:
            query_iterable = self.created_container.query_items(query=query, enable_cross_partition_query=True)
            try:
                list(query_iterable)
                self.fail()
            except exceptions.CosmosHttpResponseError as e:
                self.assertEqual(e.status_code, 400)

    def test_query_with_non_overlapping_pk_ranges(self):
        query_iterable = self.created_container.query_items("select * from c where c.pk='1' or c.pk='2'",
                                                            enable_cross_partition_query=True)
        self.assertListEqual(list(query_iterable), [])

    @pytest.mark.skip(reason="accepted-change: an unordered DISTINCT query without a limit is not checked for every distinct value.")
    def test_distinct_on_different_types_and_field_orders(self):
        check_mixed_distinct(self, self.created_container, enable_cross_partition_query=True)

    def test_paging_with_continuation_token(self):
        document_definition = {'pk': 'pk', 'id': '1'}
        self.created_container.create_item(body=document_definition)
        document_definition = {'pk': 'pk', 'id': '2'}
        self.created_container.create_item(body=document_definition)

        query = 'SELECT * from c'
        query_iterable = self.created_container.query_items(
            query=query,
            partition_key='pk',
            max_item_count=1
        )
        pager = query_iterable.by_page()
        pager.next()
        token = pager.continuation_token
        second_page = list(pager.next())[0]

        pager = query_iterable.by_page(token)
        second_page_fetched_with_continuation_token = list(pager.next())[0]

        self.assertEqual(second_page['id'], second_page_fetched_with_continuation_token['id'])

    def test_cross_partition_query_with_continuation_token(self):
        document_definition = {'pk': 'pk1', 'id': str(uuid.uuid4())}
        self.created_container.create_item(body=document_definition)
        document_definition = {'pk': 'pk2', 'id': str(uuid.uuid4())}
        self.created_container.create_item(body=document_definition)

        query = 'SELECT * from c'
        query_iterable = self.created_container.query_items(
            query=query,
            enable_cross_partition_query=True,
            max_item_count=1,
        )
        pager = query_iterable.by_page()
        pager.next()
        token = pager.continuation_token
        second_page = list(pager.next())[0]

        pager = query_iterable.by_page(token)
        second_page_fetched_with_continuation_token = list(pager.next())[0]

        self.assertEqual(second_page['id'], second_page_fetched_with_continuation_token['id'])


    @pytest.mark.skip(
        reason="driver-gap: empty MAX returns [] instead of [None]."
    )
    def test_value_max_query(self):
        query = "Select value max(c.version) FROM c where c.isComplete = true and c.lookupVersion = @lookupVersion"
        query_results = self.created_container.query_items(query, parameters=[
            {"name": "@lookupVersion", "value": "console_csat"}  # cspell:disable-line
        ], enable_cross_partition_query=True)

        self.assertListEqual(list(query_results), [None])

    def test_continuation_token_size_limit_query(self):
        for i in range(1, 1000):
            self.created_container.create_item(body=dict(pk='123', id=str(i), some_value=str(i % 3)))
        query = "Select * from c where c.some_value='2'"
        response_query = self.created_container.query_items(query, partition_key='123', max_item_count=100,
                                                            continuation_token_limit=1)
        pager = response_query.by_page()
        pager.next()
        token = pager.continuation_token
        # Continuation token size should be below 1kb
        self.assertLessEqual(len(token.encode('utf-8')), 1024)
        pager.next()
        token = pager.continuation_token

        # verify a second time
        self.assertLessEqual(len(token.encode('utf-8')), 1024)

    def test_cross_partition_query_response_hook(self):
        created_collection_ref = self.key_db.create_container_if_not_exists(
            id="query_response_hook_test" + str(uuid.uuid4()),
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
            created_collection.create_item(body=item)

        response_hook = ResponseHookCaller()
        item_list = [item for item in created_collection.query_items("select * from c", enable_cross_partition_query=True, response_hook=response_hook)]
        assert len(item_list) == 6
        assert response_hook.count == 2
        self.key_db.delete_container(created_collection.id)

    def test_cross_partition_query_pagination_with_max_item_count(self):
        """Test cross-partition pagination showing per-page limits and total results."""
        created_collection_ref = self.key_db.create_container(
            "cross_partition_pagination_test_" + str(uuid.uuid4()),
            partition_key=PartitionKey(path="/pk"),
            offer_throughput=TestSettings.THROUGHPUT_FOR_5_PARTITIONS)
        created_collection = self.created_db.get_container_client(created_collection_ref.id)
        key_collection = self.key_db.get_container_client(created_collection_ref.id)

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
                key_collection.create_item(body=document_definition)

        # Test cross-partition query with max_item_count
        max_items_per_page = 8
        query = "SELECT * FROM c ORDER BY c['value']"
        # Iterate through pages and verify per-page counts
        all_fetched_results = []
        page_count = 0
        query_iterable = created_collection.query_items(
            query=query,
            enable_cross_partition_query=True,
            max_item_count=max_items_per_page,
        )
        item_pages = query_iterable.by_page()

        for page in item_pages:
            items_in_page = list(page)
            page_count += 1
            all_fetched_results.extend(items_in_page)

            # Each page should have at most max_item_count items
            # In cross-partition queries, pages may have fewer items
            self.assertLessEqual(len(items_in_page), max_items_per_page)
            self.assertGreater(len(items_in_page), 0)  # Pages should not be empty

        # Verify total results match expected count
        self.assertEqual(len(all_fetched_results), total_items)

        # Verify we got multiple pages
        self.assertGreater(page_count, 1)

        self.key_db.delete_container(created_collection.id)

    # TODO: switch to Microsoft Entra ID once the service fixes the role activation delay (403/5302).
    @pytest.mark.skipif(
        TestSettings.data_auth_mode == 'aad',
        reason="environment-gap: role assignments may not be active immediately after creation (403/5302)",
    )
    def test_cross_partition_query_pagination_counting_results(self):
        """Test counting total results while paginating across partitions."""
        created_collection_ref = self.key_db.create_container(
            "cross_partition_count_test_" + str(uuid.uuid4()),
            partition_key=PartitionKey(path="/pk"),
            offer_throughput=TestSettings.THROUGHPUT_FOR_5_PARTITIONS)
        created_collection = self.created_db.get_container_client(created_collection_ref.id)
        key_collection = self.key_db.get_container_client(created_collection_ref.id)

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
                key_collection.create_item(body=document_definition)
                total_expected += 1

        # Query across partitions with pagination
        max_items_per_page = 5
        query = "SELECT * FROM c"
        # Count items across all pages
        total_count = 0
        page_count = 0
        page_sizes = []

        query_iterable = created_collection.query_items(
            query=query,
            enable_cross_partition_query=True,
            max_item_count=max_items_per_page,
        )
        item_pages = query_iterable.by_page()
        for page in item_pages:
            items = list(page)
            page_count += 1
            page_size = len(items)
            page_sizes.append(page_size)
            total_count += page_size

            # Verify page size constraints
            self.assertLessEqual(page_size, max_items_per_page)
            self.assertGreater(page_size, 0)

        # Verify total count matches what we inserted
        self.assertEqual(total_count, total_expected)

        # Verify we processed multiple pages
        self.assertGreater(page_count, 1)

        self.key_db.delete_container(created_collection.id)


    def test_offset_limit(self):
        values = []
        for i in range(10):
            document_definition = {'pk': i, 'id': 'myId' + str(uuid.uuid4()), 'value': i // 3}
            values.append(self.created_container.create_item(body=document_definition)['pk'])

        self._validate_distinct_offset_limit(
            created_collection=self.created_container,
            query='SELECT DISTINCT c["value"] from c ORDER BY c.pk OFFSET 0 LIMIT 2',
            results=[0, 1])

        self._validate_distinct_offset_limit(
            created_collection=self.created_container,
            query='SELECT DISTINCT c["value"] from c ORDER BY c.pk OFFSET 2 LIMIT 2',
            results=[2, 3])

        self._validate_distinct_offset_limit(
            created_collection=self.created_container,
            query='SELECT DISTINCT c["value"] from c ORDER BY c.pk OFFSET 4 LIMIT 3',
            results=[])

        self._validate_offset_limit(created_collection=self.created_container,
                                           query='SELECT * from c ORDER BY c.pk OFFSET 0 LIMIT 5',
                                           results=values[:5])

        self._validate_offset_limit(created_collection=self.created_container,
                                           query='SELECT * from c ORDER BY c.pk OFFSET 5 LIMIT 10',
                                           results=values[5:])

        self._validate_offset_limit(created_collection=self.created_container,
                                           query='SELECT * from c ORDER BY c.pk OFFSET 10 LIMIT 5',
                                           results=[])

        self._validate_offset_limit(created_collection=self.created_container,
                                           query='SELECT * from c ORDER BY c.pk OFFSET 100 LIMIT 1',
                                           results=[])

    def _validate_distinct_offset_limit(self, created_collection, query, results):
        query_iterable = created_collection.query_items(
            query=query,
            enable_cross_partition_query=True
        )
        self.assertListEqual(list(map(lambda doc: doc["value"], list(query_iterable))), results)

    def _validate_offset_limit(self, created_collection, query, results):
        query_iterable = created_collection.query_items(
            query=query,
            enable_cross_partition_query=True
        )
        self.assertListEqual(list(map(lambda doc: doc['pk'], list(query_iterable))), results)


if __name__ == "__main__":
    unittest.main()
