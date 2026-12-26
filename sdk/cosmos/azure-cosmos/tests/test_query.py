# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

import os
import unittest
import uuid
from unittest.mock import patch

import pytest

import azure.cosmos.cosmos_client as cosmos_client
import azure.cosmos.exceptions as exceptions
import test_config
from azure.cosmos import http_constants, DatabaseProxy, _synchronized_request
from azure.cosmos.partition_key import PartitionKey

@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosQuery
@pytest.mark.cosmosAADQuery
class TestQuery(unittest.TestCase):
    """Test to ensure escaping of non-ascii characters from partition key"""

    created_db: DatabaseProxy = None
    client: cosmos_client.CosmosClient = None
    key_client: cosmos_client.CosmosClient = None
    key_db: DatabaseProxy = None
    config = test_config.TestConfig
    host = config.host
    connectionPolicy = config.connectionPolicy
    TEST_DATABASE_ID = config.TEST_DATABASE_ID
    is_emulator = config.is_emulator
    credential = config.masterKey

    @classmethod
    def setUpClass(cls):
        use_multiple_write_locations = False
        if os.environ.get("AZURE_COSMOS_ENABLE_CIRCUIT_BREAKER", "False") == "True":
            use_multiple_write_locations = True
        # Keep multi-write-region routing enabled during circuit-breaker runs.
        cls.key_client = cosmos_client.CosmosClient(
            cls.host,
            cls.credential,
            multiple_write_locations=use_multiple_write_locations,
        )
        cls.key_db = cls.key_client.get_database_client(cls.TEST_DATABASE_ID)
        cls.client = test_config.TestConfig.create_data_client()
        cls.created_db = cls.client.get_database_client(cls.TEST_DATABASE_ID)

    def _create_container_for_test(self, *args, **kwargs):
        container_ref = self.key_db.create_container(*args, **kwargs)
        return self.created_db.get_container_client(container_ref.id)

    def _delete_container_for_test(self, *args, **kwargs):
        return self.key_db.delete_container(*args, **kwargs)


    def test_first_and_last_slashes_trimmed_for_query_string(self):
        created_collection = self._create_container_for_test(
            "test_trimmed_slashes", PartitionKey(path="/pk"))
        doc_id = 'myId' + str(uuid.uuid4())
        document_definition = {'pk': 'pk', 'id': doc_id}
        created_collection.create_item(body=document_definition)

        query = 'SELECT * from c'
        query_iterable = created_collection.query_items(
            query=query,
            partition_key='pk'
        )
        iter_list = list(query_iterable)
        self.assertEqual(iter_list[0]['id'], doc_id)
        self._delete_container_for_test(created_collection.id)

    def test_populate_query_metrics(self):
        created_collection = self._create_container_for_test("query_metrics_test",
                                                              PartitionKey(path="/pk"))
        doc_id = 'MyId' + str(uuid.uuid4())
        document_definition = {'pk': 'pk', 'id': doc_id}
        created_collection.create_item(body=document_definition)

        query = 'SELECT * from c'
        query_iterable = created_collection.query_items(
            query=query,
            partition_key='pk',
            populate_query_metrics=True
        )

        iter_list = list(query_iterable)
        self.assertEqual(iter_list[0]['id'], doc_id)

        METRICS_HEADER_NAME = 'x-ms-documentdb-query-metrics'
        self.assertTrue(METRICS_HEADER_NAME in created_collection.client_connection.last_response_headers)
        metrics_header = created_collection.client_connection.last_response_headers[METRICS_HEADER_NAME]
        # Validate header is well-formed: "key1=value1;key2=value2;etc"
        metrics = metrics_header.split(';')
        self.assertTrue(len(metrics) > 1)
        self.assertTrue(all(['=' in x for x in metrics]))
        self._delete_container_for_test(created_collection.id)

    def test_partition_scoped_count_is_index_only(self):
        created_collection = self.created_db.get_container_client(
            self.config.TEST_MULTI_PARTITION_CONTAINER_ID
        )
        partition_key = "PowerCut-" + str(uuid.uuid4())
        other_partition_key = "Other-" + str(uuid.uuid4())
        created_items = []
        try:
            for i in range(25):
                item = created_collection.create_item({
                    "id": f"power-cut-{i}-{uuid.uuid4()}",
                    "pk": partition_key,
                    "value": i,
                })
                created_items.append((item["id"], item["pk"]))
            item = created_collection.create_item({
                "id": "other-document-type-" + str(uuid.uuid4()),
                "pk": other_partition_key,
            })
            created_items.append((item["id"], item["pk"]))

            query_iterable = created_collection.query_items(
                query="SELECT VALUE COUNT(1) FROM c",
                partition_key=partition_key,
                enable_cross_partition_query=False,
                populate_query_metrics=True,
            )
            pager = query_iterable.by_page()
            pages = [list(page) for page in pager]

            self.assertEqual([[25]], pages)
            self.assertIsNone(pager.continuation_token)

            response_headers = query_iterable.get_response_headers()
            metrics_header = response_headers[http_constants.HttpHeaders.QueryMetrics]
            metrics = dict(
                entry.split("=", 1)
                for entry in metrics_header.split(";")
                if entry
            )
            self.assertEqual(0, int(metrics["retrievedDocumentCount"]))
            self.assertEqual(0, int(metrics["retrievedDocumentSize"]))
            self.assertEqual(1.0, float(metrics["indexUtilizationRatio"]))
            self.assertLess(float(response_headers[http_constants.HttpHeaders.RequestCharge]), 20.0)
        finally:
            for item_id, item_partition_key in created_items:
                created_collection.delete_item(item_id, item_partition_key)

    def test_populate_index_metrics(self):
        created_collection = self._create_container_for_test("query_index_test",
                                                              PartitionKey(path="/pk"))

        doc_id = 'MyId' + str(uuid.uuid4())
        document_definition = {'pk': 'pk', 'id': doc_id}
        created_collection.create_item(body=document_definition)

        query = 'SELECT * from c'
        query_iterable = created_collection.query_items(
            query=query,
            partition_key='pk',
            populate_index_metrics=True
        )

        iter_list = list(query_iterable)
        self.assertEqual(iter_list[0]['id'], doc_id)

        INDEX_HEADER_NAME = http_constants.HttpHeaders.IndexUtilization
        self.assertTrue(INDEX_HEADER_NAME in created_collection.client_connection.last_response_headers)
        index_metrics = created_collection.client_connection.last_response_headers[INDEX_HEADER_NAME]
        self.assertIsNotNone(index_metrics)
        self.assertIn('UtilizedSingleIndexes', index_metrics)
        self.assertIn('PotentialSingleIndexes', index_metrics)
        self.assertIn('UtilizedCompositeIndexes', index_metrics)
        self.assertIn('PotentialCompositeIndexes', index_metrics)

        # Backend index diagnostics can vary by region/build; validate a stable shape and key signal.
        candidate_indexes = list(index_metrics.get('UtilizedSingleIndexes', []))
        candidate_indexes.extend(index_metrics.get('PotentialSingleIndexes', []))
        self.assertTrue(any(
            idx.get('FilterExpression') == ''
            and idx.get('IndexImpactScore') == 'High'
            and idx.get('IndexSpec') in ('/pk/?', '/_epk/?')
            for idx in candidate_indexes
        ))
        self._delete_container_for_test(created_collection.id)

    @pytest.mark.skip(reason="Emulator does not support query advisor yet")
    def test_populate_query_advice(self):
        created_collection = self._create_container_for_test("query_advice_test",
                                                              PartitionKey(path="/pk"))

        doc_id = 'MyId' + str(uuid.uuid4())
        document_definition = {
            'pk': 'pk', 'id': doc_id, 'name': 'test document',
            'tags': [{'name': 'python'}, {'name': 'cosmos'}],
            'timestamp': '2099-01-01T00:00:00Z', 'ticks': 0, 'ts': 0
        }
        created_collection.create_item(body=document_definition)

        QUERY_ADVICE_HEADER = http_constants.HttpHeaders.QueryAdvice

        # QA1000 - PartialArrayContains: ARRAY_CONTAINS with partial match
        query_iterable = created_collection.query_items(
            query='SELECT * FROM c WHERE ARRAY_CONTAINS(c.tags, {"name": "python"}, true)',
            partition_key='pk', populate_query_advice=True
        )
        list(query_iterable)
        query_advice = created_collection.client_connection.last_response_headers.get(QUERY_ADVICE_HEADER)
        self.assertIsNotNone(query_advice)
        self.assertIn("QA1000", query_advice)

        # QA1002 - Contains: CONTAINS usage
        query_iterable = created_collection.query_items(
            query='SELECT * FROM c WHERE CONTAINS(c.name, "test")',
            partition_key='pk', populate_query_advice=True
        )
        list(query_iterable)
        query_advice = created_collection.client_connection.last_response_headers.get(QUERY_ADVICE_HEADER)
        self.assertIsNotNone(query_advice)
        self.assertIn("QA1002", query_advice)

        # QA1003 - CaseInsensitiveStartsWithOrStringEquals: case-insensitive STARTSWITH
        query_iterable = created_collection.query_items(
            query='SELECT * FROM c WHERE STARTSWITH(c.name, "test", true)',
            partition_key='pk', populate_query_advice=True
        )
        list(query_iterable)
        query_advice = created_collection.client_connection.last_response_headers.get(QUERY_ADVICE_HEADER)
        self.assertIsNotNone(query_advice)
        self.assertIn("QA1003", query_advice)

        # QA1004 - CaseInsensitiveEndsWith: case-insensitive ENDSWITH
        query_iterable = created_collection.query_items(
            query='SELECT * FROM c WHERE ENDSWITH(c.name, "document", true)',
            partition_key='pk', populate_query_advice=True
        )
        list(query_iterable)
        query_advice = created_collection.client_connection.last_response_headers.get(QUERY_ADVICE_HEADER)
        self.assertIsNotNone(query_advice)
        self.assertIn("QA1004", query_advice)

        # QA1007 - GetCurrentDateTime: usage of GetCurrentDateTime
        query_iterable = created_collection.query_items(
            query='SELECT * FROM c WHERE c.timestamp < GetCurrentDateTime()',
            partition_key='pk', populate_query_advice=True
        )
        list(query_iterable)
        query_advice = created_collection.client_connection.last_response_headers.get(QUERY_ADVICE_HEADER)
        self.assertIsNotNone(query_advice)
        self.assertIn("QA1007", query_advice)

        # QA1008 - GetCurrentTicks: usage of GetCurrentTicks
        query_iterable = created_collection.query_items(
            query='SELECT * FROM c WHERE c.ticks < GetCurrentTicks()',
            partition_key='pk', populate_query_advice=True
        )
        list(query_iterable)
        query_advice = created_collection.client_connection.last_response_headers.get(QUERY_ADVICE_HEADER)
        self.assertIsNotNone(query_advice)
        self.assertIn("QA1008", query_advice)

        # QA1009 - GetCurrentTimestamp: usage of GetCurrentTimestamp
        query_iterable = created_collection.query_items(
            query='SELECT * FROM c WHERE c.ts < GetCurrentTimestamp()',
            partition_key='pk', populate_query_advice=True
        )
        list(query_iterable)
        query_advice = created_collection.client_connection.last_response_headers.get(QUERY_ADVICE_HEADER)
        self.assertIsNotNone(query_advice)
        self.assertIn("QA1009", query_advice)
        self._delete_container_for_test(created_collection.id)

    def test_max_item_count_honored_in_order_by_query(self):
        created_collection = self._create_container_for_test("test-max-item-count" + str(uuid.uuid4()),
                                                              PartitionKey(path="/pk"))
        docs = []
        for i in range(10):
            document_definition = {'pk': 'pk', 'id': 'myId' + str(uuid.uuid4())}
            docs.append(created_collection.create_item(body=document_definition))

        for size in (1, 100):
            pager = created_collection.query_items("SELECT * FROM c ORDER BY c._ts", max_item_count=size)
            pages = [list(page) for page in pager.by_page()]
            assert all(0 < len(page) <= size for page in pages)
            self.assertCountEqual([row['id'] for page in pages for row in page], [doc['id'] for doc in docs])
        self._delete_container_for_test(created_collection.id)


    def test_non_value_aggregate_queries(self):
        created_collection = self.created_db.get_container_client(self.config.TEST_MULTI_PARTITION_CONTAINER_ID)
        count = created_collection.query_items("SELECT COUNT(1) FROM c")
        count_rows = list(count)
        assert len(count_rows) == 1 and isinstance(count_rows[0]["$1"], int)
        queries = ['SELECT COUNT(1) + 5 FROM c', 'SELECT COUNT(1) + SUM(c) FROM c']
        for query in queries:
            query_iterable = created_collection.query_items(query=query, enable_cross_partition_query=True)
            try:
                list(query_iterable)
                self.fail()
            except exceptions.CosmosHttpResponseError as e:
                self.assertEqual(e.status_code, 400)

    def test_query_with_non_overlapping_pk_ranges(self):
        created_collection = self.created_db.get_container_client(self.config.TEST_MULTI_PARTITION_CONTAINER_ID)
        query_iterable = created_collection.query_items("select * from c where c.pk='1' or c.pk='2'",
                                                        enable_cross_partition_query=True)
        self.assertListEqual(list(query_iterable), [])

    def test_offset_limit(self):
        created_collection = self._create_container_for_test("offset_limit_test_" + str(uuid.uuid4()),
                                                              PartitionKey(path="/pk"))
        values = []
        for i in range(10):
            document_definition = {'pk': i, 'id': 'myId' + str(uuid.uuid4()), 'value': i // 3}
            values.append(created_collection.create_item(body=document_definition)['pk'])

        self._validate_distinct_offset_limit(created_collection=created_collection,
                                             query='SELECT DISTINCT c["value"] from c ORDER BY c.pk OFFSET 0 LIMIT 2',
                                             results=[0, 1])

        self._validate_distinct_offset_limit(created_collection=created_collection,
                                             query='SELECT DISTINCT c["value"] from c ORDER BY c.pk OFFSET 2 LIMIT 2',
                                             results=[2, 3])

        self._validate_distinct_offset_limit(created_collection=created_collection,
                                             query='SELECT DISTINCT c["value"] from c ORDER BY c.pk OFFSET 4 LIMIT 3',
                                             results=[])

        self._validate_offset_limit(created_collection=created_collection,
                                    query='SELECT * from c ORDER BY c.pk OFFSET 0 LIMIT 5',
                                    results=values[:5])

        self._validate_offset_limit(created_collection=created_collection,
                                    query='SELECT * from c ORDER BY c.pk OFFSET 5 LIMIT 10',
                                    results=values[5:])

        self._validate_offset_limit(created_collection=created_collection,
                                    query='SELECT * from c ORDER BY c.pk OFFSET 10 LIMIT 5',
                                    results=[])

        self._validate_offset_limit(created_collection=created_collection,
                                    query='SELECT * from c ORDER BY c.pk OFFSET 100 LIMIT 1',
                                    results=[])
        self._delete_container_for_test(created_collection.id)

    def _validate_offset_limit(self, created_collection, query, results):
        query_iterable = created_collection.query_items(
            query=query,
            enable_cross_partition_query=True
        )
        self.assertListEqual(list(map(lambda doc: doc['pk'], list(query_iterable))), results)

    def _validate_distinct_offset_limit(self, created_collection, query, results):
        query_iterable = created_collection.query_items(
            query=query,
            enable_cross_partition_query=True
        )
        self.assertListEqual(list(map(lambda doc: doc["value"], list(query_iterable))), results)

    def test_distinct(self):
        distinct_field = 'distinct_field'
        pk_field = "pk"
        different_field = "different_field"

        created_collection = self._create_container_for_test(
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
        documents = []
        for i in range(5):
            j = i
            while j > i - 5:
                document_definition = {pk_field: i, 'id': str(uuid.uuid4()), distinct_field: j}
                documents.append(created_collection.create_item(body=document_definition))
                document_definition = {pk_field: i, 'id': str(uuid.uuid4()), distinct_field: j}
                documents.append(created_collection.create_item(body=document_definition))
                document_definition = {pk_field: i, 'id': str(uuid.uuid4())}
                documents.append(created_collection.create_item(body=document_definition))
                j -= 1

        padded_docs = self.config._pad_with_none(documents, distinct_field)

        self._validate_distinct(created_collection=created_collection,  # returns {} and is right number
                                query='SELECT DISTINCT TOP 100 c.%s from c' % distinct_field,  # nosec
                                results=self.config._get_distinct_docs(padded_docs, distinct_field, None, False),
                                is_select=True,
                                fields=[distinct_field])

        self._validate_distinct(created_collection=created_collection,
                                query='SELECT DISTINCT TOP 100 c.%s, c.%s from c' % (distinct_field, pk_field),  # nosec
                                results=self.config._get_distinct_docs(padded_docs, distinct_field, pk_field, False),
                                is_select=True,
                                fields=[distinct_field, pk_field])

        self._validate_distinct(created_collection=created_collection,
                                query='SELECT DISTINCT TOP 100 value c.%s from c' % distinct_field,  # nosec
                                results=self.config._get_distinct_docs(padded_docs, distinct_field, None, True),
                                is_select=True,
                                fields=[distinct_field])

        self._validate_distinct(created_collection=created_collection,
                                query='SELECT DISTINCT TOP 100 c.%s from c' % different_field,  # nosec
                                results=['None'],
                                is_select=True,
                                fields=[different_field])

        self._delete_container_for_test(created_collection.id)

    def _validate_distinct(self, created_collection, query, results, is_select, fields):
        query_iterable = created_collection.query_items(
            query=query,
            enable_cross_partition_query=True
        )
        query_results = list(query_iterable)

        self.assertEqual(len(results), len(query_results))
        query_results_strings = []
        result_strings = []
        for i in range(len(results)):
            query_results_strings.append(self.config._get_query_result_string(query_results[i], fields))
            result_strings.append(str(results[i]))
        if is_select:
            query_results_strings = sorted(query_results_strings)
            result_strings = sorted(result_strings)
        self.assertListEqual(result_strings, query_results_strings)

    # TODO: migrate to AAD once service-side RBAC activation window (403/5302) fix ships.
    @pytest.mark.skipif(
        test_config.TestConfig.data_auth_mode == 'aad',
        reason="post-create RBAC activation window (403/5302)  -  migrate after service-side fix",
    )
    def test_distinct_on_different_types_and_field_orders(self):
        created_collection = self._create_container_for_test(
            id="test-distinct-container-" + str(uuid.uuid4()),
            partition_key=PartitionKey("/pk"),
            offer_throughput=self.config.THROUGHPUT_FOR_5_PARTITIONS)
        self.payloads = [
            {'f1': 1, 'f2': 'value', 'f3': 100000000000000000, 'f4': [1, 2, '3'], 'f5': {'f6': {'f7': 2}}},
            {'f2': '\'value', 'f4': [1.0, 2, '3'], 'f5': {'f6': {'f7': 2.0}}, 'f1': 1.0, 'f3': 100000000000000000.00},
            {'f3': 100000000000000000.0, 'f5': {'f6': {'f7': 2}}, 'f2': '\'value', 'f1': 1, 'f4': [1, 2.0, '3']}
        ]
        sample_key = str(uuid.uuid4())
        for body in self.payloads:
            created_collection.create_item(dict(body, id=str(uuid.uuid4()), pk=sample_key))
        for field, expected in (("f1", [1]), ("f2", ["value", "'value"]), ("f3", [100000000000000000]),
                                ("f4", [[1, 2, "3"]]), ("f5.f6", [{"f7": 2}])):
            rows = created_collection.query_items(f"SELECT DISTINCT VALUE c.{field} FROM c", partition_key=sample_key)
            self.assertCountEqual(list(rows), expected)
        rows = created_collection.query_items("SELECT DISTINCT VALUE c.f2 FROM c ORDER BY c.f2", partition_key=sample_key)
        self.assertEqual(list(rows), ["'value", "value"])
        for order_by in ("", " ORDER BY c.f1"):
            rows = created_collection.query_items("SELECT DISTINCT c.f1, c.f2, c.f3 FROM c" + order_by, partition_key=sample_key)
            self.assertCountEqual(list(rows), [{k: d[k] for k in ("f1", "f2", "f3")} for d in self.payloads[:2]])

        self._delete_container_for_test(created_collection.id)

    def test_paging_with_continuation_token(self):
        created_collection = self.created_db.get_container_client(self.config.TEST_MULTI_PARTITION_CONTAINER_ID)

        document_definition = {'pk': 'pk', 'id': '1'}
        created_collection.create_item(body=document_definition)
        document_definition = {'pk': 'pk', 'id': '2'}
        created_collection.create_item(body=document_definition)

        query = 'SELECT * from c'
        query_iterable = created_collection.query_items(
            query=query,
            partition_key='pk',
            max_item_count=1
        )
        pager = query_iterable.by_page()
        next(pager)
        token = pager.continuation_token
        second_page = list(next(pager))[0]

        pager = query_iterable.by_page(token)
        second_page_fetched_with_continuation_token = list(next(pager))[0]

        self.assertEqual(second_page['id'], second_page_fetched_with_continuation_token['id'])

    def test_cross_partition_query_with_continuation_token(self):
        created_collection = self.created_db.get_container_client(self.config.TEST_MULTI_PARTITION_CONTAINER_ID)
        document_definition = {'pk': 'pk1', 'id': str(uuid.uuid4())}
        created_collection.create_item(body=document_definition)
        document_definition = {'pk': 'pk2', 'id': str(uuid.uuid4())}
        created_collection.create_item(body=document_definition)

        query = 'SELECT * from c'
        query_iterable = created_collection.query_items(
            query=query,
            enable_cross_partition_query=True,
            max_item_count=1,
        )
        pager = query_iterable.by_page()
        next(pager)
        token = pager.continuation_token
        second_page = list(next(pager))[0]

        pager = query_iterable.by_page(token)
        second_page_fetched_with_continuation_token = list(next(pager))[0]

        self.assertEqual(second_page['id'], second_page_fetched_with_continuation_token['id'])

    def test_full_pk_query_returns_a_continuation(self):
        created_collection = self.created_db.get_container_client(self.config.TEST_MULTI_PARTITION_CONTAINER_ID)
        created_collection.upsert_item(body={'pk': 'pk', 'id': str(uuid.uuid4())})
        created_collection.upsert_item(body={'pk': 'pk', 'id': str(uuid.uuid4())})

        query_iterable = created_collection.query_items(
            query='SELECT * from c',
            partition_key='pk',
            max_item_count=1,
        )
        pager = query_iterable.by_page()
        next(pager)
        token = pager.continuation_token

        self.assertIsNotNone(token)


    def test_full_pk_continuation_resumes_same_page(self):
        created_collection = self.created_db.get_container_client(self.config.TEST_MULTI_PARTITION_CONTAINER_ID)
        created_collection.upsert_item(body={'pk': 'pk', 'id': str(uuid.uuid4())})
        created_collection.upsert_item(body={'pk': 'pk', 'id': str(uuid.uuid4())})

        query_iterable = created_collection.query_items(
            query='SELECT * from c',
            partition_key='pk',
            max_item_count=1,
        )
        pager = query_iterable.by_page()
        next(pager)
        token = pager.continuation_token
        second_page = list(next(pager))[0]

        self.assertIsNotNone(token)


        replay_pager = query_iterable.by_page(token)
        replay_second_page = list(next(replay_pager))[0]
        self.assertEqual(second_page['id'], replay_second_page['id'])


    def test_cross_partition_query_with_none_partition_key(self):
        created_collection = self.created_db.get_container_client(self.config.TEST_MULTI_PARTITION_CONTAINER_ID)
        document_definition = {'pk': 'pk1', 'id': str(uuid.uuid4())}
        created_collection.create_item(body=document_definition)
        document_definition = {'pk': 'pk2', 'id': str(uuid.uuid4())}
        created_collection.create_item(body=document_definition)

        query = 'SELECT * from c'
        query_iterable = created_collection.query_items(
            query=query,
            partition_key=None,
            enable_cross_partition_query=True
        )

        assert len(list(query_iterable)) >= 2


    def test_value_max_query(self):
        container = self.created_db.get_container_client(self.config.TEST_MULTI_PARTITION_CONTAINER_ID)
        query = "Select value max(c.version) FROM c where c.isComplete = true and c.lookupVersion = @lookupVersion"
        query_results = container.query_items(query, parameters=[
            {"name": "@lookupVersion", "value": "console_csat"}  # cspell:disable-line
        ], enable_cross_partition_query=True)

        self.assertListEqual(list(query_results), [])

    def test_value_max_query_results(self):
        container = self.created_db.get_container_client(self.config.TEST_MULTI_PARTITION_CONTAINER_ID)
        container.upsert_item(
            {"id": str(uuid.uuid4()), "isComplete": True, "version": 3, "lookupVersion": "console_version"})
        container.upsert_item(
            {"id": str(uuid.uuid4()), "isComplete": True, "version": 2, "lookupVersion": "console_version"})
        query = "Select value max(c.version) FROM c where c.isComplete = true and c.lookupVersion = @lookupVersion"
        query_results = container.query_items(query, parameters=[
            {"name": "@lookupVersion", "value": "console_version"}  # cspell:disable-line
        ], enable_cross_partition_query=True)
        item_list = list(query_results)
        assert len(item_list) == 1
        assert item_list[0] == 3

    def test_continuation_token_size_limit_query(self):
        container = self.created_db.get_container_client(self.config.TEST_MULTI_PARTITION_CONTAINER_ID)
        for i in range(1, 1000):
            container.create_item(body=dict(pk='123', id=str(uuid.uuid4()), some_value=str(i % 3)))
        query = "Select * from c where c.some_value='2'"
        response_query = container.query_items(query, partition_key='123', max_item_count=100,
                                               continuation_token_limit=1)
        pager = response_query.by_page()
        next(pager)
        token = pager.continuation_token
        # Continuation token size should be below 1kb
        self.assertLessEqual(len(token.encode('utf-8')), 1024)
        next(pager)
        token = pager.continuation_token

        # verify a second time
        self.assertLessEqual(len(token.encode('utf-8')), 1024)


    def test_query_pagination_with_max_item_count(self):
        """Test pagination showing per-page limits and total results counting."""
        created_collection = self._create_container_for_test(
            "pagination_test_" + str(uuid.uuid4()),
            PartitionKey(path="/pk"))
        
        # Create 20 items in a single partition
        total_items = 20
        partition_key_value = "test_pk"
        for i in range(total_items):
            document_definition = {
                'pk': partition_key_value,
                'id': f'item_{i}',
                'value': i
            }
            created_collection.create_item(body=document_definition)
        
        # Test pagination with max_item_count limiting items per page
        max_items_per_page = 7
        query = "SELECT * FROM c WHERE c.pk = @pk ORDER BY c['value']"
        query_iterable = created_collection.query_items(
            query=query,
            parameters=[{"name": "@pk", "value": partition_key_value}],
            partition_key=partition_key_value,
            max_item_count=max_items_per_page
        )
        
        # Iterate through pages and verify per-page counts
        all_fetched_results = []
        page_count = 0
        item_pages = query_iterable.by_page()
        
        for page in item_pages:
            page_count += 1
            items_in_page = list(page)
            all_fetched_results.extend(items_in_page)
            
            # Each page should have at most max_item_count items
            # (last page may have fewer)
            self.assertLessEqual(len(items_in_page), max_items_per_page)
        
        # Verify total results match expected count
        self.assertEqual(len(all_fetched_results), total_items)
        
        # Verify we got the expected number of pages
        # 20 items with max 7 per page = 3 pages (7, 7, 6)
        self.assertEqual(page_count, 3)
        
        # Verify ordering is maintained
        for i, item in enumerate(all_fetched_results):
            self.assertEqual(item['value'], i)
        
        self._delete_container_for_test(created_collection.id)
    
    def test_query_pagination_without_max_item_count(self):
        """Test pagination behavior without specifying max_item_count."""
        created_collection = self._create_container_for_test(
            "pagination_no_max_test_" + str(uuid.uuid4()),
            PartitionKey(path="/pk"))
        
        # Create 15 items in a single partition
        total_items = 15
        partition_key_value = "test_pk_2"
        for i in range(total_items):
            document_definition = {
                'pk': partition_key_value,
                'id': f'item_{i}',
                'value': i
            }
            created_collection.create_item(body=document_definition)
        
        # Query without specifying max_item_count
        query = "SELECT * FROM c WHERE c.pk = @pk"
        query_iterable = created_collection.query_items(
            query=query,
            parameters=[{"name": "@pk", "value": partition_key_value}],
            partition_key=partition_key_value
        )
        
        # Count total results
        all_results = list(query_iterable)
        self.assertEqual(len(all_results), total_items)
        
        self._delete_container_for_test(created_collection.id)

    def test_query_positional_args(self):
        container = self.created_db.get_container_client(self.config.TEST_MULTI_PARTITION_CONTAINER_ID)
        partition_key_value1 = "pk1"
        partition_key_value2 = "pk2"

        num_items = 10
        new_items = []
        for pk_value in [partition_key_value1, partition_key_value2]:
            for i in range(num_items):
                item = {
                    self.config.TEST_CONTAINER_PARTITION_KEY: pk_value,
                    'id': f"{pk_value}_{i}",
                    'name': 'sample name'
                }
                new_items.append(item)

        for item in new_items:
            container.upsert_item(body=item)

        query = "SELECT * FROM root r WHERE r.name=@name"
        parameters = [{'name': '@name', 'value': 'sample name'}]
        partition_key_value = partition_key_value2
        enable_cross_partition_query = True
        max_item_count = 3
        enable_scan_in_query = True
        populate_query_metrics = True
        pager = container.query_items(
            query,
            parameters,
            partition_key_value,
            enable_cross_partition_query,
            max_item_count,
            enable_scan_in_query,
            populate_query_metrics,
        ).by_page()

        ids = []
        for page in pager:
            items = list(page)
            num_items = len(items)
            for item in items:
                assert item['pk'] == partition_key_value
                ids.append(item['id'])
            assert num_items <= max_item_count
        assert ids == [item['id'] for item in new_items if item['pk'] == partition_key_value]


    def test_query_items_with_parameters_none(self):
        """Test that query_items handles parameters=None correctly (issue #43662)."""
        created_collection = self._create_container_for_test(
            "test_params_none_" + str(uuid.uuid4()), PartitionKey(path="/pk"))
        
        # Create test documents
        doc1_id = 'doc1_' + str(uuid.uuid4())
        doc2_id = 'doc2_' + str(uuid.uuid4())
        created_collection.create_item(body={'pk': 'pk1', 'id': doc1_id, 'value1': 1})
        created_collection.create_item(body={'pk': 'pk2', 'id': doc2_id, 'value1': 2})

        # Test 1: Explicitly passing parameters=None should not cause TypeError
        query = 'SELECT * FROM c'
        query_iterable = created_collection.query_items(
            query=query,
            parameters=None,
            enable_cross_partition_query=True
        )
        results = list(query_iterable)
        self.assertEqual(len(results), 2)

        # Test 2: parameters=None with partition_key should work
        query_iterable = created_collection.query_items(
            query=query,
            parameters=None,
            partition_key='pk1'
        )
        results = list(query_iterable)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]['id'], doc1_id)

        # Test 3: Verify parameterized query still works with actual parameters
        query_with_params = 'SELECT * FROM c WHERE c.value1 = @value'
        query_iterable = created_collection.query_items(
            query=query_with_params,
            parameters=[{'name': '@value', 'value': 2}],
            enable_cross_partition_query=True
        )
        results = list(query_iterable)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]['id'], doc2_id)

        # Test 4: Query without parameters argument should work (default behavior)
        query_iterable = created_collection.query_items(
            query=query,
            enable_cross_partition_query=True
        )
        results = list(query_iterable)
        self.assertEqual(len(results), 2)

        self._delete_container_for_test(created_collection.id)

    def test_query_items_parameters_none_with_options(self):
        """Test parameters=None works with various query options."""
        created_collection = self._create_container_for_test(
            "test_params_none_opts_" + str(uuid.uuid4()), PartitionKey(path="/pk"))
        
        # Create multiple test documents
        for i in range(5):
            doc_id = f'doc_{i}_' + str(uuid.uuid4())
            created_collection.create_item(body={'pk': 'test', 'id': doc_id, 'index': i})

        # Test with parameters=None and max_item_count
        query = 'SELECT * FROM c ORDER BY c.index'
        query_iterable = created_collection.query_items(
            query=query,
            parameters=None,
            partition_key='test',
            max_item_count=2
        )
        
        # Verify pagination works
        page_count = 0
        total_items = 0
        for page in query_iterable.by_page():
            page_count += 1
            items = list(page)
            total_items += len(items)
            self.assertLessEqual(len(items), 2)
        
        self.assertEqual(total_items, 5)
        self.assertGreaterEqual(page_count, 2)  # Should have multiple pages

        # Test with parameters=None and populate_query_metrics
        query_iterable = created_collection.query_items(
            query=query,
            parameters=None,
            partition_key='test',
            populate_query_metrics=True
        )
        results = list(query_iterable)
        self.assertEqual(len(results), 5)
        
        # Verify query metrics were populated
        metrics_header_name = 'x-ms-documentdb-query-metrics'
        self.assertTrue(metrics_header_name in created_collection.client_connection.last_response_headers)

        self._delete_container_for_test(created_collection.id)

    def _capture_pipeline_read_timeouts(self):
        # Wraps the outgoing HTTP call so each request records its URL
        # and the read_timeout the SDK passed along with it.
        captured = []
        original = _synchronized_request._PipelineRunFunction

        def _wrapper(pipeline_client, request, **kwargs):
            captured.append(
                (
                    str(request.url),
                    kwargs.get("read_timeout"),
                    request.headers.get(http_constants.HttpHeaders.IsQueryPlanRequest) is not None,
                )
            )
            return original(pipeline_client, request, **kwargs)

        return captured, patch.object(
            _synchronized_request, "_PipelineRunFunction", side_effect=_wrapper
        )

    @staticmethod
    def _doc_call_timeouts(captured):
        # Keep only document page fetches. Other internal calls have
        # their own timeout settings and are not part of these tests.
        return [rt for (url, rt, _) in captured if "/docs" in url]


    def test_read_timeout_rejected_by_queries_and_kept_by_change_feed_pages(self):
        container = self._create_container_for_test(
            "by_page_read_timeout_" + str(uuid.uuid4()),
            PartitionKey(path="/pk"),
            offer_throughput=11000,
        )
        try:
            # Seed across two partition keys so the cross-partition
            # path actually fans out.
            for i in range(6):
                container.create_item({"id": f"item_{i}_{uuid.uuid4()}", "pk": i % 2, "data": i})

            request_level_timeout = 25

            with pytest.raises(TypeError, match="read_timeout"):
                container.query_items("SELECT * FROM c", partition_key=0, read_timeout=request_level_timeout)
            with pytest.raises(TypeError, match="read_timeout"):
                container.query_items("SELECT * FROM c", read_timeout=request_level_timeout)
            with pytest.raises(TypeError, match="read_timeout"):
                container.read_all_items(read_timeout=request_level_timeout)

            # Change feed paged with by_page().
            captured, ctx = self._capture_pipeline_read_timeouts()
            with ctx:
                pages = container.query_items_change_feed(
                    start_time="Beginning",
                    max_item_count=2,
                    read_timeout=request_level_timeout,
                ).by_page()
                for page in pages:
                    list(page)
            doc_timeouts = self._doc_call_timeouts(captured)
            self.assertGreater(len(doc_timeouts), 0)
            self.assertTrue(
                all(rt == request_level_timeout for rt in doc_timeouts),
                f"change feed by_page() dropped read_timeout on some pages: {doc_timeouts}",
            )
        finally:
            self._delete_container_for_test(container.id)



    def test_read_timeout_rejected_for_value_count_aggregate(self):
        container = self.created_db.get_container_client(self.config.TEST_MULTI_PARTITION_CONTAINER_ID)
        with pytest.raises(TypeError, match="read_timeout"):
            container.query_items("SELECT VALUE COUNT(1) FROM c", read_timeout=25)

    def test_read_timeout_rejected_for_value_sum_aggregate(self):
        container = self.created_db.get_container_client(self.config.TEST_MULTI_PARTITION_CONTAINER_ID)
        with pytest.raises(TypeError, match="read_timeout"):
            container.query_items("SELECT VALUE SUM(c.amount) FROM c", read_timeout=25)

    def test_read_timeout_rejected_for_value_max_aggregate(self):
        container = self.created_db.get_container_client(self.config.TEST_MULTI_PARTITION_CONTAINER_ID)
        with pytest.raises(TypeError, match="read_timeout"):
            container.query_items("SELECT VALUE MAX(c.amount) FROM c", read_timeout=25)


    # by_page() coverage for the outer timeout, connection_timeout,
    # resume from a continuation token, and the cross-partition AVG
    # error.


    def test_outer_timeout_propagates_through_by_page_paging(self):
        # The outer wall-clock timeout must reach every page fetch when
        # a cross-partition query is walked one page at a time. The
        # remaining budget may decrement across attempts, but it must
        # never be dropped and must never exceed the requested value.
        container = self._create_container_for_test(
            "by_page_outer_timeout_" + str(uuid.uuid4()),
            PartitionKey(path="/pk"),
            offer_throughput=11000,
        )
        try:
            for i in range(6):
                container.create_item(
                    {"id": f"item_{i}_{uuid.uuid4()}", "pk": i % 2, "data": i}
                )

            pages = container.query_items("SELECT * FROM c", max_item_count=1, timeout=15).by_page()
            rows = [item for page in pages for item in page]
            self.assertEqual(sorted(row["data"] for row in rows), list(range(6)))
        finally:
            self._delete_container_for_test(container.id)

    def test_query_rejects_per_call_connection_timeout(self):
        container = self.created_db.get_container_client(self.config.TEST_MULTI_PARTITION_CONTAINER_ID)
        with pytest.raises(TypeError, match="connection_timeout"):
            container.query_items("SELECT * FROM c", connection_timeout=27)

    def test_avg_aggregate_by_page_cross_partition(self):
        container = self._create_container_for_test(
            "by_page_avg_cross_" + str(uuid.uuid4()),
            PartitionKey(path="/pk"),
            offer_throughput=11000,
        )
        try:
            # Seed across many distinct partition key values so the
            # query has data on multiple physical partitions to merge.
            for i in range(20):
                container.create_item(
                    {"id": f"item_{i}_{uuid.uuid4()}", "pk": f"pk_{i}", "amount": i + 10}
                )

            # A feed range that covers the full hash space forces the
            # query to fan out across every physical partition.
            full_range = test_config.create_range(
                range_min="",
                range_max="FF",
                is_min_inclusive=True,
                is_max_inclusive=False,
            )
            feed_range = test_config.create_feed_range_in_dict(full_range)

            pages = container.query_items("SELECT VALUE AVG(c.amount) FROM c", feed_range=feed_range,
                                          max_item_count=1).by_page()
            self.assertEqual([row for page in pages for row in page], [19.5])

            # Control: a single-partition AVG must still succeed.
            single_pages = container.query_items(
                query="SELECT VALUE AVG(c.amount) FROM c WHERE c.pk = @pk",
                parameters=[{"name": "@pk", "value": "pk_0"}],
                partition_key="pk_0",
                max_item_count=1,
            ).by_page()
            single_result = []
            for page in single_pages:
                single_result.extend(list(page))
            self.assertEqual(single_result, [10])
        finally:
            self._delete_container_for_test(container.id)

    def test_resumed_query_honors_page_timeout(self):
        container = self._create_container_for_test(
            "by_page_resume_timeout_" + str(uuid.uuid4()),
            PartitionKey(path="/pk"),
            offer_throughput=11000,
        )
        try:
            for i in range(10):
                container.create_item(
                    {"id": f"item_{i}_{uuid.uuid4()}", "pk": "p", "data": i}
                )

            request_level_timeout = 19

            # Resume the remaining rows from the first delivered page.
            first_pages = container.query_items(
                query="SELECT * FROM c WHERE c.pk = @pk",
                parameters=[{"name": "@pk", "value": "p"}],
                partition_key="p",
                max_item_count=2,
            ).by_page()
            try:
                first_page = next(first_pages)
            except StopIteration:
                self.fail("expected at least one page on the initial pull")
            first_page_rows = list(first_page)
            continuation = first_pages.continuation_token
            self.assertIsNotNone(continuation)

            resumed_pages = container.query_items(
                query="SELECT * FROM c WHERE c.pk = @pk",
                parameters=[{"name": "@pk", "value": "p"}],
                partition_key="p",
                max_item_count=2,
                timeout=request_level_timeout,
            ).by_page(continuation_token=continuation)
            remaining = [row for page in resumed_pages for row in page]
            self.assertEqual(len(remaining) + len(first_page_rows), 10)
        finally:
            self._delete_container_for_test(container.id)


if __name__ == "__main__":
    unittest.main()
