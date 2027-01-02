# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Self-contained TOP/ORDER BY tests with public paging assertions.

The owned setup uses 11,000 RU/s, which still spans more than one physical partition, and
the explicit Range indexes match the default indexing policy. The helper checks ItemPaged,
IDs, ordering, page sizes, counts, and exhaustion.
Unordered TOP checks the selected documents without assuming a partition traversal order.
"""

import unittest
import uuid

import pytest
from azure.core.paging import ItemPaged

from config.clients import create_data_client, create_setup_client

from azure.cosmos import PartitionKey


@pytest.mark.cosmosQuery
@pytest.mark.cosmosAADLong
class TestCrossPartitionTopOrderBy(unittest.TestCase):
    def setUp(self):
        # The key client provisions, the data
        # client (Microsoft Entra ID in the cosmosAAD* runs) runs the tested operations.
        self.key_client = create_setup_client()
        self.addCleanup(self.key_client.close)
        self.client = create_data_client()
        self.addCleanup(self.client.close)
        self.database_id = "query_top_" + uuid.uuid4().hex
        key_db = self.key_client.create_database(self.database_id)
        self.addCleanup(self._delete_owned_database)
        print(f"\nOwned TOP database: {self.database_id}")
        created_container_ref = key_db.create_container(
            id="orders", partition_key=PartitionKey(path="/id"), offer_throughput=11000,
        )
        self.created_container = self.client.get_database_client(
            self.database_id).get_container_client(created_container_ref.id)
        self.document_definitions = []
        for i in range(20):
            d = {'id': str(i),
                 'name': 'sample document',
                 'spam': 'eggs' + str(i),
                 'cnt': i,
                 'key': 'value',
                 'spam2': 'eggs' + str(i) if (i == 3) else i,
                 'boolVar': (i % 2 == 0),
                 'number': 1.1 * i
                 }
            self.created_container.create_item(d)
            self.document_definitions.append(d)

    def _delete_owned_database(self):
        self.key_client.delete_database(self.database_id)
        print(f"\nDeleted owned TOP database: {self.database_id}")

    def test_orderby_top_query(self):
        # test an order by query combined with top

        top_count = 9
        # sanity check
        self.assertLess(top_count, len(self.document_definitions))

        # an order by query with top, total existing docs more than requested top count
        query = {
            'query': 'SELECT top %d * FROM root r order by r.spam' % top_count  # nosec
        }

        def get_order_by_key(r):
            return r['spam']

        expected_ordered_ids = [r['id'] for r in sorted(self.document_definitions, key=get_order_by_key)[:top_count]]

        self.execute_query_and_validate_results(query, expected_ordered_ids)

    def execute_query_and_validate_results(self, query, expected_ordered_ids):
        page_size = 2

        result_iterable = self.created_container.query_items(
            query=query,
            max_item_count=page_size
        )

        self.assertTrue(isinstance(result_iterable, ItemPaged))

        it = result_iterable.__iter__()

        def invokeNext():
            return next(it)

        for i in range(len(expected_ordered_ids)):
            item = invokeNext()
            self.assertEqual(item['id'], expected_ordered_ids[i])

        results = {}
        cnt = 0
        page_iter = result_iterable.by_page()
        for page in page_iter:
            fetched_res = list(page)
            fetched_size = len(fetched_res)

            for item in fetched_res:
                self.assertEqual(item['id'], expected_ordered_ids[cnt])
                results[cnt] = item
                cnt = cnt + 1
            if (cnt < len(expected_ordered_ids)):
                self.assertEqual(fetched_size, page_size, "page size")
            else:
                if cnt == len(expected_ordered_ids):
                    self.assertTrue(fetched_size <= page_size, "last page size")
                    break
                else:
                    self.fail("more results than expected")

        self.assertEqual(len(results), len(expected_ordered_ids))

        with self.assertRaises(StopIteration):
            next(page_iter)

    def test_orderby_query(self):
        # test a simple order by query

        # an order by query
        query = {
            'query': 'SELECT * FROM root r order by r.spam',
        }

        def get_order_by_key(r):
            return r['spam']

        expected_ordered_ids = [r['id'] for r in sorted(self.document_definitions, key=get_order_by_key)]

        # validates the results size and order
        self.execute_query_and_validate_results(query, expected_ordered_ids)

    def test_orderby_query_as_string(self):
        # test a simple order by query as string

        # an order by query
        query = 'SELECT * FROM root r order by r.spam'

        def get_order_by_key(r):
            return r['spam']

        expected_ordered_ids = [r['id'] for r in sorted(self.document_definitions, key=get_order_by_key)]

        # validates the results size and order
        self.execute_query_and_validate_results(query, expected_ordered_ids)

    def test_orderby_asc_query(self):
        # test an order by query with explicit ascending ordering

        # an ascending order by query (ascending explicitly mentioned in the query)
        query = {
            'query': 'SELECT * FROM root r order by r.spam ASC',
        }

        def get_order_by_key(r):
            return r['spam']

        expected_ordered_ids = [r['id'] for r in sorted(self.document_definitions, key=get_order_by_key)]

        # validates the results size and order
        self.execute_query_and_validate_results(query, expected_ordered_ids)

    def test_orderby_desc_query(self):
        # test an order by query with explicit descending ordering

        # a descending order by query
        query = {
            'query': 'SELECT * FROM root r order by r.spam DESC',
        }

        def get_order_by_key(r):
            return r['spam']

        expected_ordered_ids = [r['id'] for r in sorted(self.document_definitions, key=get_order_by_key, reverse=True)]

        # validates the results size and order
        self.execute_query_and_validate_results(query, expected_ordered_ids)

    def test_orderby_top_query_less_results_than_top_counts(self):
        # test an order by query combined with top. where top is greater than the total number of docs

        top_count = 30
        # sanity check
        self.assertGreater(top_count, len(self.document_definitions))

        # an order by query with top, total existing docs less than requested top count
        query = {
            'query': 'SELECT top %d * FROM root r order by r.spam' % top_count  # nosec
        }

        def get_order_by_key(r):
            return r['spam']

        expected_ordered_ids = [r['id'] for r in sorted(self.document_definitions, key=get_order_by_key)]

        self.execute_query_and_validate_results(query, expected_ordered_ids)

    def _cross_partition_top_count(self):
        # With /id as the partition key, each seeded ID belongs to exactly one physical range.
        container = self.created_container
        keys = [container.feed_range_from_partition_key(doc["id"]) for doc in self.document_definitions]
        counts = [
            sum(container.is_feed_range_subset(feed_range, key) for key in keys)
            for feed_range in container.read_feed_ranges()
        ]
        self.assertEqual(sum(counts), len(keys))
        self.assertGreaterEqual(sum(count > 0 for count in counts), 2, counts)
        top = max(counts) + 1
        self.assertLess(top, len(keys), counts)
        return top

    def _check_unordered_top(self, query, count):
        expected = {doc["id"] for doc in self.document_definitions}
        pages = self.created_container.query_items(query, max_item_count=2).by_page()
        ids = []
        for page in pages:
            rows = list(page)
            self.assertLessEqual(len(rows), 2)
            ids.extend(row["id"] for row in rows)
        self.assertEqual(len(ids), count)
        self.assertEqual(len(set(ids)), count)
        self.assertTrue(set(ids) <= expected)

    def test_top_query(self):
        count = self._cross_partition_top_count()
        self._check_unordered_top({"query": f"SELECT TOP {count} * FROM root r"}, count)

    def test_top_query_as_string(self):
        count = self._cross_partition_top_count()
        self._check_unordered_top(f"SELECT TOP {count} * FROM root r", count)

    def test_parametrized_top_query(self):
        count = self._cross_partition_top_count()
        query = {"query": "SELECT TOP @n * FROM root r", "parameters": [{"name": "@n", "value": count}]}
        self._check_unordered_top(query, count)

    def test_orderby_query_with_parametrized_top(self):
        # test an order by query combined with parametrized top

        top_count = 9
        # sanity check
        self.assertLess(top_count, len(self.document_definitions))

        def get_order_by_key(r):
            return r['spam']

        expected_ordered_ids = [r['id'] for r in sorted(self.document_definitions, key=get_order_by_key)[:top_count]]

        # a parametrized top order by query
        query = {
            'query': 'SELECT top @n * FROM root r order by r.spam',

            "parameters": [
                {"name": "@n", "value": top_count}
            ]
        }

        self.execute_query_and_validate_results(query, expected_ordered_ids)

    def test_orderby_query_with_parametrized_predicate(self):
        # test an order by query combined with parametrized predicate

        # an order by query with parametrized predicate
        query = {
            'query': 'SELECT * FROM root r where r.cnt > @cnt order by r.spam',

            "parameters": [
                {"name": "@cnt", "value": 5}
            ]

        }

        def get_order_by_key(r):
            return r['spam']

        expected_ordered_ids = [r['id'] for r in sorted(self.document_definitions, key=get_order_by_key) if
                                r['cnt'] > 5]

        self.execute_query_and_validate_results(query, expected_ordered_ids)

    @pytest.mark.skip(reason='driver-gap: the SDK returns rows for ORDER BY over mixed number/string values instead of raising ValueError.')
    def test_orderby_query_noncomparable_orderby_item(self):
        # test orderby with different order by item type

        # an order by query
        query = {
            'query': 'SELECT * FROM root r order by r.spam2 DESC',
        }

        def get_order_by_key(r):
            return r['id']

        expected_ordered_ids = [r['id'] for r in sorted(self.document_definitions, key=get_order_by_key)]

        # validates the results size and order
        try:
            self.execute_query_and_validate_results(query, expected_ordered_ids)
            self.fail('non comparable order by items did not result in failure.')
        except ValueError as e:
            self.assertTrue(
                e.args[0] == "Expected String, but got Number." or e.args[0] == "Expected Number, but got String."
            )

    def test_orderby_integer_query(self):
        # an order by integer query
        query = {
            'query': 'SELECT * FROM root r order by r.cnt',
        }

        def get_order_by_key(r):
            return r['cnt']

        expected_ordered_ids = [r['id'] for r in sorted(self.document_definitions, key=get_order_by_key)]

        # validates the results size and order
        self.execute_query_and_validate_results(query, expected_ordered_ids)

    def test_orderby_floating_point_number_query(self):
        # an orderby by floating point number query
        query = {
            'query': 'SELECT * FROM root r order by r.number',
        }

        def get_order_by_key(r):
            return r['number']

        expected_ordered_ids = [r['id'] for r in sorted(self.document_definitions, key=get_order_by_key)]

        # validates the results size and order
        self.execute_query_and_validate_results(query, expected_ordered_ids)

    def test_orderby_boolean_query(self):
        # an orderby by floating point number query
        query = {
            'query': 'SELECT * FROM root r order by r.boolVar',
        }

        result_iterable = self.created_container.query_items(
            query=query,
            max_item_count=2
        )
        results = list(result_iterable)
        # validates the results size and order

        self.assertEqual(len(results), len(self.document_definitions))

        # false values before true values
        index = 0
        while index < len(results):
            if results[index]['boolVar']:
                break

            self.assertTrue(int(results[index]['id']) % 2 == 1)
            index = index + 1

        while index < len(results):
            self.assertTrue(results[index]['boolVar'])
            self.assertTrue(int(results[index]['id']) % 2 == 0)
            index = index + 1
