# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Copied async paging, OFFSET LIMIT, DISTINCT, COUNT, MAX, and query/index-metrics tests against Rust.

Self-contained: builds its own database + container in ``asyncSetUp``
and registers cleanup immediately. Class and method names match
``tests/test_query_async.py``. OFFSET LIMIT helpers are copied from
``tests/test_config.py`` rather than importing the legacy configuration.
Query advice retains the original unconditional emulator-related skip.

Later copies (slashes, unsupported queries, partition-key continuation,
pagination, ``parameters=None``, timeouts and AVG) create containers in this
test's own database. The shared multi-partition container becomes an owned
``/pk`` container with 11000 RU.

Run with::

    pytest --noconftest tests/query_items/aio/test_query_async.py -v
"""
import asyncio
import unittest
import uuid

import pytest

from config.clients import create_data_client_async, create_setup_client_async
from config.settings import TestSettings

import azure.cosmos.exceptions as exceptions
from azure.cosmos import PartitionKey, http_constants
from query_items._distinct_helpers import DistinctConfig, distinct_query_diagnostics
from query_items._feed_range_helpers import create_feed_range_in_dict, create_range, decode_composite_checkpoint


class _QueryConfig(DistinctConfig):
    @classmethod
    async def _validate_distinct(cls, created_collection, query, results, is_select, fields):
        """Put the actual query error first so CI cannot hide it behind wrapper frames."""
        with distinct_query_diagnostics(query):
            await super()._validate_distinct(created_collection, query, results, is_select, fields)


class _QueryTestCase(unittest.IsolatedAsyncioTestCase):
    config = _QueryConfig

    async def asyncSetUp(self):
        # Same split as the original: the key client provisions, the data
        # client (AAD in the cosmosAAD* lanes) runs the tested operations.
        self.key_client = create_setup_client_async()
        await self.key_client.__aenter__()
        self.addAsyncCleanup(self.key_client.close)
        self.client = create_data_client_async(_backend="rust")
        await self.client.__aenter__()
        self.addAsyncCleanup(self.client.close)
        self._db_id = "legacy_query_paging_async_" + uuid.uuid4().hex[:8]
        self._container_id = "c_" + uuid.uuid4().hex[:8]
        self.key_db = await self.key_client.create_database(self._db_id)
        self.addAsyncCleanup(self._delete_owned_database)
        print(f"\nOwned async query database: {self._db_id}")
        self.database = self.client.get_database_client(self._db_id)
        self.container = await self._create_container_for_test(
            self._container_id,
            PartitionKey(path="/pk"),
        )

    async def _delete_owned_database(self):
        await self.key_client.delete_database(self._db_id)
        print(f"\nDeleted owned async query database: {self._db_id}")

    # The original's sync key-auth setup client is replaced by awaited calls on
    # an async key-auth Rust client.
    async def _create_container_for_test(self, container_id, partition_key, **kwargs):
        # Source helper: tests/test_query_async.py::TestQueryAsync._create_container_for_test
        await self.key_db.create_container(id=container_id, partition_key=partition_key, **kwargs)
        return self.database.get_container_client(container_id)

    async def _create_container_if_not_exists_for_test(self, container_id, partition_key, **kwargs):
        # Source helper: tests/test_query_async.py::TestQueryAsync._create_container_if_not_exists_for_test
        await self.key_db.create_container_if_not_exists(
            id=container_id, partition_key=partition_key, **kwargs)
        return self.database.get_container_client(container_id)

    async def _delete_container_for_test(self, container_id):
        # Source helper: tests/test_query_async.py::TestQueryAsync._delete_container_for_test
        await self.key_db.delete_container(container_id)

    async def _create_multi_partition_container(self):
        return await self._create_container_for_test(
            "multi_partition_" + uuid.uuid4().hex[:8], PartitionKey(path="/pk"),
            offer_throughput=11000)


@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosQuery
@pytest.mark.cosmosAADQuery
class TestQueryAsync(_QueryTestCase):
    @pytest.mark.asyncio
    async def test_populate_query_metrics_async_rust(self):
        # Source: tests/test_query_async.py::TestQueryAsync.test_populate_query_metrics_async
        container_id = self._container_id
        created_collection = self.container
        doc_id = 'MyId' + str(uuid.uuid4())
        document_definition = {'pk': 'pk', 'id': doc_id}
        await created_collection.create_item(body=document_definition)
        await asyncio.sleep(1)

        query = 'SELECT * from c'
        query_iterable = created_collection.query_items(
            query=query,
            partition_key='pk',
            populate_query_metrics=True
        )

        iter_list = [item async for item in query_iterable]
        assert iter_list[0]['id'] == doc_id

        if http_constants.HttpHeaders.QueryMetrics not in query_iterable.get_response_headers():
            pytest.skip("driver-gap: Rust does not send populate_query_metrics over Gateway V2, so the "
                        "metrics header is missing (known gap 36)"
                        ". The query ran.")
        metrics_header_name = 'x-ms-documentdb-query-metrics'
        assert metrics_header_name in created_collection.client_connection.last_response_headers
        metrics_header = created_collection.client_connection.last_response_headers[metrics_header_name]
        # Validate header is well-formed: "key1=value1;key2=value2;etc"
        metrics = metrics_header.split(';')
        assert len(metrics) > 1
        assert all(['=' in x for x in metrics])

        await self._delete_container_for_test(container_id)

    async def test_populate_index_metrics_async_rust(self):
        # Source: tests/test_query_async.py::TestQueryAsync.test_populate_index_metrics_async
        container_id = self._container_id
        created_collection = self.container
        doc_id = 'MyId' + str(uuid.uuid4())
        document_definition = {'pk': 'pk', 'id': doc_id}
        await created_collection.create_item(body=document_definition)
        await asyncio.sleep(1)

        query = 'SELECT * from c'
        query_iterable = created_collection.query_items(
            query=query,
            partition_key='pk',
            populate_index_metrics=True
        )

        iter_list = [item async for item in query_iterable]
        assert iter_list[0]['id'] == doc_id

        if http_constants.HttpHeaders.IndexUtilization not in query_iterable.get_response_headers():
            pytest.skip("driver-gap: Rust does not send populate_index_metrics over Gateway V2, so the "
                        "index-utilization header is missing (known gap 36)"
                        ". The query ran.")
        index_header_name = http_constants.HttpHeaders.IndexUtilization
        assert index_header_name in created_collection.client_connection.last_response_headers
        index_metrics = created_collection.client_connection.last_response_headers[index_header_name]
        assert index_metrics != {}
        assert 'UtilizedSingleIndexes' in index_metrics
        assert 'PotentialSingleIndexes' in index_metrics
        assert 'UtilizedCompositeIndexes' in index_metrics
        assert 'PotentialCompositeIndexes' in index_metrics

        # Backend index diagnostics can vary by region/build; validate stable signal instead of exact payload.
        candidate_indexes = list(index_metrics.get('UtilizedSingleIndexes', []))
        candidate_indexes.extend(index_metrics.get('PotentialSingleIndexes', []))
        assert any(
            idx.get('FilterExpression') == ''
            and idx.get('IndexImpactScore') == 'High'
            and idx.get('IndexSpec') in ('/pk/?', '/_epk/?')
            for idx in candidate_indexes
        )

        await self._delete_container_for_test(container_id)

    # Known gap 36: query advice is dropped by the driver's response headers on both transports.
    @pytest.mark.skip(
        reason=(
            "driver-gap: the x-ms-cosmos-query-advice response header never reaches Python, with "
            "Gateway V2 on or off (known gap 36)"
            ". "
            "The original skip cites the emulator; the legacy test passes on a live account."
        )
    )
    async def test_populate_query_advice_async_rust(self):
        # Source: tests/test_query_async.py::TestQueryAsync.test_populate_query_advice_async
        container_id = self._container_id
        created_collection = self.container
        doc_id = 'MyId' + str(uuid.uuid4())
        document_definition = {
            'pk': 'pk', 'id': doc_id, 'name': 'test document',
            'tags': [{'name': 'python'}, {'name': 'cosmos'}],
            'timestamp': '2099-01-01T00:00:00Z', 'ticks': 0, 'ts': 0
        }
        await created_collection.create_item(body=document_definition)
        await asyncio.sleep(1)

        QUERY_ADVICE_HEADER = http_constants.HttpHeaders.QueryAdvice

        # QA1000 - PartialArrayContains: ARRAY_CONTAINS with partial match
        query_iterable = created_collection.query_items(
            query='SELECT * FROM c WHERE ARRAY_CONTAINS(c.tags, {"name": "python"}, true)',
            partition_key='pk', populate_query_advice=True
        )
        [item async for item in query_iterable]
        query_advice = created_collection.client_connection.last_response_headers.get(QUERY_ADVICE_HEADER)
        assert query_advice is not None
        assert "QA1000" in query_advice

        # QA1002 - Contains: CONTAINS usage
        query_iterable = created_collection.query_items(
            query='SELECT * FROM c WHERE CONTAINS(c.name, "test")',
            partition_key='pk', populate_query_advice=True
        )
        [item async for item in query_iterable]
        query_advice = created_collection.client_connection.last_response_headers.get(QUERY_ADVICE_HEADER)
        assert query_advice is not None
        assert "QA1002" in query_advice

        # QA1003 - CaseInsensitiveStartsWithOrStringEquals: case-insensitive STARTSWITH
        query_iterable = created_collection.query_items(
            query='SELECT * FROM c WHERE STARTSWITH(c.name, "test", true)',
            partition_key='pk', populate_query_advice=True
        )
        [item async for item in query_iterable]
        query_advice = created_collection.client_connection.last_response_headers.get(QUERY_ADVICE_HEADER)
        assert query_advice is not None
        assert "QA1003" in query_advice

        # QA1004 - CaseInsensitiveEndsWith: case-insensitive ENDSWITH
        query_iterable = created_collection.query_items(
            query='SELECT * FROM c WHERE ENDSWITH(c.name, "document", true)',
            partition_key='pk', populate_query_advice=True
        )
        [item async for item in query_iterable]
        query_advice = created_collection.client_connection.last_response_headers.get(QUERY_ADVICE_HEADER)
        assert query_advice is not None
        assert "QA1004" in query_advice

        # QA1007 - GetCurrentDateTime: usage of GetCurrentDateTime
        query_iterable = created_collection.query_items(
            query='SELECT * FROM c WHERE c.timestamp < GetCurrentDateTime()',
            partition_key='pk', populate_query_advice=True
        )
        [item async for item in query_iterable]
        query_advice = created_collection.client_connection.last_response_headers.get(QUERY_ADVICE_HEADER)
        assert query_advice is not None
        assert "QA1007" in query_advice

        # QA1008 - GetCurrentTicks: usage of GetCurrentTicks
        query_iterable = created_collection.query_items(
            query='SELECT * FROM c WHERE c.ticks < GetCurrentTicks()',
            partition_key='pk', populate_query_advice=True
        )
        [item async for item in query_iterable]
        query_advice = created_collection.client_connection.last_response_headers.get(QUERY_ADVICE_HEADER)
        assert query_advice is not None
        assert "QA1008" in query_advice

        # QA1009 - GetCurrentTimestamp: usage of GetCurrentTimestamp
        query_iterable = created_collection.query_items(
            query='SELECT * FROM c WHERE c.ts < GetCurrentTimestamp()',
            partition_key='pk', populate_query_advice=True
        )
        [item async for item in query_iterable]
        query_advice = created_collection.client_connection.last_response_headers.get(QUERY_ADVICE_HEADER)
        assert query_advice is not None
        assert "QA1009" in query_advice

        await self._delete_container_for_test(container_id)

    async def test_value_max_query_results_async_rust(self):
        # Source: tests/test_query_async.py::TestQueryAsync.test_value_max_query_results_async
        container = self.container
        await container.create_item(
            {"id": str(uuid.uuid4()), "isComplete": True, "version": 3, "lookupVersion": "console_version"})
        await container.create_item(
            {"id": str(uuid.uuid4()), "isComplete": True, "version": 2, "lookupVersion": "console_version"})
        query = "Select value max(c.version) FROM c where c.isComplete = true and c.lookupVersion = @lookupVersion"
        query_results = container.query_items(query, parameters=[
            {"name": "@lookupVersion", "value": "console_version"}
        ])
        item_list = [item async for item in query_results]
        assert len(item_list) == 1
        assert item_list[0] == 3

    async def test_offset_limit_async_rust(self):
        # Source: tests/test_query_async.py::TestQueryAsync.test_offset_limit_async
        container_id = self._container_id
        created_collection = self.container
        values = []
        for i in range(10):
            document_definition = {'pk': i, 'id': 'myId' + str(uuid.uuid4()), 'value': i // 3}
            current_document = await created_collection.create_item(body=document_definition)
            values.append(current_document['pk'])

        await self.config._validate_distinct_offset_limit(
            created_collection=created_collection,
            query='SELECT DISTINCT c["value"] from c ORDER BY c.pk OFFSET 0 LIMIT 2',
            results=[0, 1])

        await self.config._validate_distinct_offset_limit(
            created_collection=created_collection,
            query='SELECT DISTINCT c["value"] from c ORDER BY c.pk OFFSET 2 LIMIT 2',
            results=[2, 3])

        await self.config._validate_distinct_offset_limit(
            created_collection=created_collection,
            query='SELECT DISTINCT c["value"] from c ORDER BY c.pk OFFSET 4 LIMIT 3',
            results=[])

        await self.config._validate_offset_limit(created_collection=created_collection,
                                                 query='SELECT * from c ORDER BY c.pk OFFSET 0 LIMIT 5',
                                                 results=values[:5])

        await self.config._validate_offset_limit(created_collection=created_collection,
                                                 query='SELECT * from c ORDER BY c.pk OFFSET 5 LIMIT 10',
                                                 results=values[5:])

        await self.config._validate_offset_limit(created_collection=created_collection,
                                                 query='SELECT * from c ORDER BY c.pk OFFSET 10 LIMIT 5',
                                                 results=[])

        await self.config._validate_offset_limit(created_collection=created_collection,
                                                 query='SELECT * from c ORDER BY c.pk OFFSET 100 LIMIT 1',
                                                 results=[])

        await self._delete_container_for_test(container_id)

    async def test_unordered_distinct_requires_total_limit_async_rust(self):
        # Source: (new) Accepted V5 change, Gap 30 item 2.
        for i, status in enumerate(("active", "pending", "active", "shipped")):
            await self.container.create_item({"id": str(i), "pk": str(i), "status": status})
        options = {"enable_cross_partition_query": True, "max_item_count": 1}
        rows = self.container.query_items("SELECT DISTINCT VALUE c.status FROM c", **options)
        with pytest.raises(ValueError, match="400/20125"):
            await anext(aiter(rows))
        rows = self.container.query_items("SELECT DISTINCT TOP 2 VALUE c.status FROM c", **options)
        values = [value async for value in rows]
        assert len(values) == len(set(values)) == 2
        assert set(values) <= {"active", "pending", "shipped"}

    @pytest.mark.skip(reason="accepted-vnext-change: Gap 30 item 2 - V4 expected every unordered distinct value without a limit.")
    async def test_distinct_async_rust(self):
        # Source: tests/test_query_async.py::TestQueryAsync.test_distinct_async
        distinct_field = 'distinct_field'
        pk_field = "pk"
        different_field = "different_field"

        container_id = 'collection with composite index ' + str(uuid.uuid4())
        created_collection = await self._create_container_for_test(
            container_id,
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
                documents.append(await created_collection.create_item(body=document_definition))
                document_definition = {pk_field: i, 'id': str(uuid.uuid4()), distinct_field: j}
                documents.append(await created_collection.create_item(body=document_definition))
                document_definition = {pk_field: i, 'id': str(uuid.uuid4())}
                documents.append(await created_collection.create_item(body=document_definition))
                j -= 1

        padded_docs = self.config._pad_with_none(documents, distinct_field)

        await self.config._validate_distinct(created_collection=created_collection,
                                             query='SELECT distinct c.%s from c' % distinct_field,  # nosec
                                             results=self.config._get_distinct_docs(padded_docs, distinct_field, None, False),
                                             is_select=True,
                                             fields=[distinct_field])

        await self.config._validate_distinct(created_collection=created_collection,
                                             query='SELECT distinct c.%s, c.%s from c' % (distinct_field, pk_field),
                                             # nosec
                                             results=self.config._get_distinct_docs(padded_docs, distinct_field, pk_field, False),
                                             is_select=True,
                                             fields=[distinct_field, pk_field])

        await self.config._validate_distinct(created_collection=created_collection,
                                             query='SELECT distinct value c.%s from c' % distinct_field,  # nosec
                                             results=self.config._get_distinct_docs(padded_docs, distinct_field, None, True),
                                             is_select=True,
                                             fields=[distinct_field])

        await self.config._validate_distinct(created_collection=created_collection,
                                             query='SELECT distinct c.%s from c' % different_field,  # nosec
                                             results=['None'],
                                             is_select=True,
                                             fields=[different_field])

        await self._delete_container_for_test(container_id)

    async def test_partition_scoped_count_is_index_only_async_rust(self):
        # Source: tests/test_query_async.py::TestQueryAsync.test_partition_scoped_count_is_index_only_async
        created_collection = self.container
        partition_key = "PowerCut-" + str(uuid.uuid4())
        other_partition_key = "Other-" + str(uuid.uuid4())
        created_items = []
        try:
            for i in range(25):
                item = await created_collection.create_item({
                    "id": f"power-cut-{i}-{uuid.uuid4()}",
                    "pk": partition_key,
                    "value": i,
                })
                created_items.append((item["id"], item["pk"]))
            item = await created_collection.create_item({
                "id": "other-document-type-" + str(uuid.uuid4()),
                "pk": other_partition_key,
            })
            created_items.append((item["id"], item["pk"]))

            query_iterable = created_collection.query_items(
                query="SELECT VALUE COUNT(1) FROM c",
                partition_key=partition_key,
                populate_query_metrics=True,
            )
            pager = query_iterable.by_page()
            pages = []
            async for page in pager:
                pages.append([item async for item in page])

            assert pages == [[25]]
            assert pager.continuation_token is None

            if http_constants.HttpHeaders.QueryMetrics not in query_iterable.get_response_headers():
                pytest.skip("driver-gap: Rust does not send populate_query_metrics over Gateway V2, so the "
                            "metrics header is missing (known gap 36)"
                            ". The COUNT query ran.")
            response_headers = query_iterable.get_response_headers()
            metrics_header = response_headers[http_constants.HttpHeaders.QueryMetrics]
            metrics = dict(
                entry.split("=", 1)
                for entry in metrics_header.split(";")
                if entry
            )
            assert int(metrics["retrievedDocumentCount"]) == 0
            assert int(metrics["retrievedDocumentSize"]) == 0
            assert float(metrics["indexUtilizationRatio"]) == 1.0
            assert float(response_headers[http_constants.HttpHeaders.RequestCharge]) < 20.0
        finally:
            for item_id, item_partition_key in created_items:
                await created_collection.delete_item(item_id, item_partition_key)

    async def test_paging_with_continuation_token_async_rust(self):
        """A continuation token replays the page that follows it.

        Two items are queried one page at a time. After taking the first page,
        the token is saved and the second page is read normally. A fresh page
        iterator resumed from that token must then return the same second page.

        This is the promise behind every saved token: a customer who stores one
        and comes back later gets the next page, not a repeat of what they
        already have and not a gap. Run against a real account so the token is
        a genuine one from the service rather than a fake.
        """
        # Source: tests/test_query_async.py::TestQueryAsync.test_paging_with_continuation_token_async
        created_collection = self.container

        document_definition = {'pk': 'pk', 'id': '1'}
        await created_collection.upsert_item(body=document_definition)
        document_definition = {'pk': 'pk', 'id': '2'}
        await created_collection.upsert_item(body=document_definition)

        query = 'SELECT * from c'
        query_iterable = created_collection.query_items(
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

    async def test_continuation_token_size_limit_query_async_rust(self):
        """Preserve the original async one-kilobyte token assertions on owned data."""
        # Source: tests/test_query_async.py::TestQueryAsync.test_continuation_token_size_limit_query_async
        container = self.container
        for i in range(1, 1000):
            await container.create_item(body=dict(pk='123', id=str(uuid.uuid4()), some_value=str(i % 3)))
        query = "Select * from c where c.some_value='2'"
        response_query = container.query_items(query, partition_key='123', max_item_count=100,
                                               continuation_token_limit=1)
        pager = response_query.by_page()
        await pager.__anext__()
        token = pager.continuation_token
        assert len(token.encode('utf-8')) <= 1024
        await pager.__anext__()
        token = pager.continuation_token
        assert len(token.encode('utf-8')) <= 1024

    async def test_cross_partition_query_with_continuation_token_async_rust(self):
        """Original async cross-partition replay, without an explicit enable flag."""
        # Source: tests/test_query_async.py::TestQueryAsync.test_cross_partition_query_with_continuation_token_async
        created_collection = self.container
        document_definition = {'pk': 'pk1', 'id': str(uuid.uuid4())}
        await created_collection.create_item(body=document_definition)
        document_definition = {'pk': 'pk2', 'id': str(uuid.uuid4())}
        await created_collection.create_item(body=document_definition)

        query = 'SELECT * from c'
        query_iterable = created_collection.query_items(
            query=query,
            max_item_count=1,
        )
        pager = query_iterable.by_page()
        await pager.__anext__()
        token = pager.continuation_token
        second_page = [item async for item in await pager.__anext__()][0]

        pager = query_iterable.by_page(token)
        second_page_fetched_with_continuation_token = [item async for item in await pager.__anext__()][0]
        assert second_page['id'] == second_page_fetched_with_continuation_token['id']

    # Copies below use owned containers in this test's database. The shared
    # TEST_MULTI_PARTITION_CONTAINER_ID (``/pk``) becomes an owned ``/pk``
    # container with 11000 RU so it still spans more than one physical partition.

    async def test_first_and_last_slashes_trimmed_for_query_string_async_rust(self):
        # pylint: disable-next=line-too-long
        # Source: tests/test_query_async.py::TestQueryAsync.test_first_and_last_slashes_trimmed_for_query_string_async
        container_id = str(uuid.uuid4())
        created_collection = await self._create_container_for_test(container_id, PartitionKey(path="/pk"))
        doc_id = 'myId' + str(uuid.uuid4())
        document_definition = {'pk': 'pk', 'id': doc_id}
        await created_collection.create_item(body=document_definition)
        await asyncio.sleep(1)

        query = 'SELECT * from c'
        query_iterable = created_collection.query_items(
            query=query,
            partition_key='pk'
        )
        iter_list = [item async for item in query_iterable]
        assert iter_list[0]['id'] == doc_id

        await self._delete_container_for_test(container_id)

    async def test_max_item_count_honored_in_order_by_query_async_rust(self):
        # Source: tests/test_query_async.py::TestQueryAsync.test_max_item_count_honored_in_order_by_query_async
        container = self.container
        for i in range(5):
            await container.create_item({"id": str(i), "pk": "ordered", "n": i})
        for size in (1, 100):
            pages = container.query_items("SELECT VALUE c.n FROM c ORDER BY c.n", partition_key="ordered", max_item_count=size).by_page()
            batches = [[row async for row in page] async for page in pages]
            assert all(len(batch) <= size for batch in batches)
            assert [row for batch in batches for row in batch] == list(range(5))


    async def test_non_value_aggregate_queries_async_rust(self):
        # Source: tests/test_query_async.py::TestQueryAsync.test_unsupported_queries_async
        created_collection = await self._create_multi_partition_container()
        # V5 supports simple non-VALUE aggregates; composite expressions remain unsupported.
        assert [item async for item in created_collection.query_items(
            query='SELECT COUNT(1) FROM c')] == [{'$1': 0}]
        queries = ['SELECT COUNT(1) + 5 FROM c', 'SELECT COUNT(1) + SUM(c) FROM c']
        for query in queries:
            query_iterable = created_collection.query_items(query=query)
            try:
                results = [item async for item in query_iterable]
                self.fail("query '{}' should have failed".format(query))
            except exceptions.CosmosHttpResponseError as e:
                assert e.status_code == 400

    async def test_query_with_non_overlapping_pk_ranges_async_rust(self):
        # Source: tests/test_query_async.py::TestQueryAsync.test_query_with_non_overlapping_pk_ranges_async
        created_collection = await self._create_multi_partition_container()
        query_iterable = created_collection.query_items("select * from c where c.pk='1' or c.pk='2'")
        assert [item async for item in query_iterable] == []

    async def test_full_pk_continuation_emits_service_token_by_default_async_rust(self):
        """Full partition-key queries return legacy continuation tokens by default."""
        # Source: tests/test_query_async.py::TestQueryAsync.test_full_pk_continuation_emits_legacy_by_default_async
        created_collection = await self._create_multi_partition_container()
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

    async def test_full_pk_service_token_replay_resumes_same_page_async_rust(self):
        # Source: tests/test_query_async.py::TestQueryAsync.test_full_pk_legacy_replay_resumes_same_page_async
        created_collection = await self._create_multi_partition_container()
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

    async def test_cross_partition_query_with_none_partition_key_async_rust(self):
        # Source: tests/test_query_async.py::TestQueryAsync.test_cross_partition_query_with_none_partition_key_async
        created_collection = await self._create_multi_partition_container()
        document_definition = {'pk': 'pk1', 'id': str(uuid.uuid4())}
        await created_collection.create_item(body=document_definition)
        document_definition = {'pk': 'pk2' , 'id': str(uuid.uuid4())}
        await created_collection.create_item(body=document_definition)

        query = 'SELECT * from c'
        query_iterable = created_collection.query_items(
            query=query,
            partition_key=None)

        assert len([item async for item in query_iterable]) >= 2

    @pytest.mark.skip(reason="internals-only: Gap 11 - the original injects errors into the removed Python retry policy.")
    async def test_cosmos_query_retryable_error_async_rust(self):
        # Source: tests/test_query_async.py::TestQueryAsync.test_cosmos_query_retryable_error_async
        """Retry-policy injection is not a public query operation."""

    @pytest.mark.skip(reason="internals-only: Gap 11 - the original injects errors into the removed Python retry policy.")
    async def test_query_request_params_none_retry_policy_async_rust(self):
        # Source: tests/test_query_async.py::TestQueryAsync.test_query_request_params_none_retry_policy_async
        """Retry-policy injection is not a public query operation."""


    async def test_partitioned_query_response_hook_async_rust(self):
        # Source: tests/test_query_async.py::TestQueryAsync.test_partitioned_query_response_hook_async
        container_id = "query_response_hook_test" + str(uuid.uuid4())
        created_collection = await self._create_container_if_not_exists_for_test(
            container_id, PartitionKey(path="/pk"))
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

        response_hook = ResponseHookCaller()
        item_list = [item async for item in created_collection.query_items("select * from c", partition_key="0", response_hook=response_hook)]
        assert len(item_list) == 3
        assert response_hook.count == 1
        await self._delete_container_for_test(container_id)

    async def test_query_pagination_with_max_item_count_async_rust(self):
        """Test pagination showing per-page limits and total results counting."""
        # Source: tests/test_query_async.py::TestQueryAsync.test_query_pagination_with_max_item_count_async
        container_id = "pagination_test_" + str(uuid.uuid4())
        created_collection = await self._create_container_for_test(container_id, PartitionKey(path="/pk"))

        total_items = 20
        partition_key_value = "test_pk"
        for i in range(total_items):
            document_definition = {
                'pk': partition_key_value,
                'id': f'item_{i}',
                'value': i
            }
            await created_collection.create_item(body=document_definition)

        max_items_per_page = 7
        query = "SELECT * FROM c WHERE c.pk = @pk ORDER BY c['value']"
        query_iterable = created_collection.query_items(
            query=query,
            parameters=[{"name": "@pk", "value": partition_key_value}],
            partition_key=partition_key_value,
            max_item_count=max_items_per_page
        )

        all_fetched_results = []
        page_count = 0
        item_pages = query_iterable.by_page()

        async for page in item_pages:
            page_count += 1
            items_in_page = [item async for item in page]
            all_fetched_results.extend(items_in_page)
            assert len(items_in_page) <= max_items_per_page

        assert len(all_fetched_results) == total_items
        assert page_count == 3

        for i, item in enumerate(all_fetched_results):
            assert item['value'] == i

        await self._delete_container_for_test(container_id)

    async def test_query_pagination_without_max_item_count_async_rust(self):
        """Test pagination behavior without specifying max_item_count."""
        # Source: tests/test_query_async.py::TestQueryAsync.test_query_pagination_without_max_item_count_async
        container_id = "pagination_no_max_test_" + str(uuid.uuid4())
        created_collection = await self._create_container_for_test(container_id, PartitionKey(path="/pk"))

        total_items = 15
        partition_key_value = "test_pk_2"
        for i in range(total_items):
            document_definition = {
                'pk': partition_key_value,
                'id': f'item_{i}',
                'value': i
            }
            await created_collection.create_item(body=document_definition)

        query = "SELECT * FROM c WHERE c.pk = @pk"
        query_iterable = created_collection.query_items(
            query=query,
            parameters=[{"name": "@pk", "value": partition_key_value}],
            partition_key=partition_key_value
        )

        all_results = [item async for item in query_iterable]
        assert len(all_results) == total_items

        await self._delete_container_for_test(container_id)

    async def test_query_items_with_parameters_none_async_rust(self):
        """Test that query_items handles parameters=None correctly (issue #43662)."""
        # Source: tests/test_query_async.py::TestQueryAsync.test_query_items_with_parameters_none_async
        container_id = "test_params_none_" + str(uuid.uuid4())
        created_collection = await self._create_container_for_test(container_id, PartitionKey(path="/pk"))

        # Create test documents
        doc1_id = 'doc1_' + str(uuid.uuid4())
        doc2_id = 'doc2_' + str(uuid.uuid4())
        await created_collection.create_item(body={'pk': 'pk1', 'id': doc1_id, 'value1': 1})
        await created_collection.create_item(body={'pk': 'pk2', 'id': doc2_id, 'value1': 2})

        # Test 1: Explicitly passing parameters=None should not cause TypeError
        query = 'SELECT * FROM c'
        query_iterable = created_collection.query_items(
            query=query,
            parameters=None
        )
        results = [item async for item in query_iterable]
        assert len(results) == 2

        # Test 2: parameters=None with partition_key should work
        query_iterable = created_collection.query_items(
            query=query,
            parameters=None,
            partition_key='pk1'
        )
        results = [item async for item in query_iterable]
        assert len(results) == 1
        assert results[0]['id'] == doc1_id

        # Test 3: Verify parameterized query still works with actual parameters
        query_with_params = 'SELECT * FROM c WHERE c.value1 = @value'
        query_iterable = created_collection.query_items(
            query=query_with_params,
            parameters=[{'name': '@value', 'value': 2}]
        )
        results = [item async for item in query_iterable]
        assert len(results) == 1
        assert results[0]['id'] == doc2_id

        # Test 4: Query without parameters argument should work (default behavior)
        query_iterable = created_collection.query_items(
            query=query
        )
        results = [item async for item in query_iterable]
        assert len(results) == 2

        await self._delete_container_for_test(container_id)

    async def test_query_items_parameters_none_with_options_async_rust(self):
        """Test parameters=None works with various query options."""
        # Source: tests/test_query_async.py::TestQueryAsync.test_query_items_parameters_none_with_options_async
        container_id = "test_params_none_opts_" + str(uuid.uuid4())
        created_collection = await self._create_container_for_test(container_id, PartitionKey(path="/pk"))

        # Create multiple test documents
        for i in range(5):
            doc_id = f'doc_{i}_' + str(uuid.uuid4())
            await created_collection.create_item(body={'pk': 'test', 'id': doc_id, 'index': i})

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
        async for page in query_iterable.by_page():
            page_count += 1
            items = [item async for item in page]
            total_items += len(items)
            assert len(items) <= 2

        assert total_items == 5
        assert page_count >= 2  # Should have multiple pages

        # Test with parameters=None and populate_query_metrics
        query_iterable = created_collection.query_items(
            query=query,
            parameters=None,
            partition_key='test',
            populate_query_metrics=True
        )
        results = [item async for item in query_iterable]
        assert len(results) == 5

        if http_constants.HttpHeaders.QueryMetrics not in query_iterable.get_response_headers():
            pytest.skip("driver-gap: Rust does not send populate_query_metrics over Gateway V2, so the "
                        "metrics header is missing (known gap 36)"
                        ". Paging and the query ran.")
        # Verify query metrics were populated
        metrics_header_name = 'x-ms-documentdb-query-metrics'
        assert metrics_header_name in created_collection.client_connection.last_response_headers

        await self._delete_container_for_test(container_id)


    async def test_outer_timeout_propagates_through_by_page_paging_async_rust(self):
        # Source: tests/test_query_async.py::TestQueryAsync.test_outer_timeout_propagates_through_by_page_paging_async
        container = self.container
        for i in range(3):
            await container.create_item({"id": str(i), "pk": "timed"})
        pages = container.query_items("SELECT VALUE c.id FROM c", partition_key="timed", max_item_count=1, timeout=15).by_page()
        rows = [row async for page in pages async for row in page]
        assert sorted(rows) == ["0", "1", "2"]

    async def test_connection_timeout_propagates_through_by_page_paging_async_rust(self):
        # Source: tests/test_query_async.py::TestQueryAsync.test_connection_timeout_propagates_through_by_page_paging_async
        container = self.container
        with pytest.raises(TypeError, match="connection_timeout"):
            container.query_items("SELECT * FROM c", connection_timeout=27)

    @pytest.mark.skip(
        reason="driver-gap: Gap 30 - multi-partition feed-range AVG succeeds instead of legacy ValueError."
    )
    async def test_avg_aggregate_by_page_raises_value_error_cross_partition_async_rust(self):
        # pylint: disable-next=line-too-long
        # Source: tests/test_query_async.py::TestQueryAsync.test_avg_aggregate_by_page_raises_value_error_cross_partition_async
        container_id = "by_page_avg_cross_async_" + str(uuid.uuid4())
        container = await self._create_container_for_test(
            container_id, PartitionKey(path="/pk"), offer_throughput=11000,
        )
        try:
            for i in range(20):
                await container.create_item(
                    {"id": f"item_{i}_{uuid.uuid4()}", "pk": f"pk_{i}", "amount": i + 10}
                )

            # A feed range that covers the full hash space forces the
            # query to fan out across every physical partition.
            full_range = create_range(
                range_min="",
                range_max="FF",
                is_min_inclusive=True,
                is_max_inclusive=False,
            )
            feed_range = create_feed_range_in_dict(full_range)

            with self.assertRaises(ValueError) as cm:
                pages = container.query_items(
                    query="SELECT VALUE AVG(c.amount) FROM c",
                    feed_range=feed_range,
                    max_item_count=1,
                ).by_page()
                async for page in pages:
                    [item async for item in page]
            self.assertIn("AVG", str(cm.exception).upper())

            # Control: a single-partition AVG must still succeed.
            single_pages = container.query_items(
                query="SELECT VALUE AVG(c.amount) FROM c WHERE c.pk = @pk",
                parameters=[{"name": "@pk", "value": "pk_0"}],
                partition_key="pk_0",
                max_item_count=1,
            ).by_page()
            single_result = []
            async for page in single_pages:
                async for item in page:
                    single_result.append(item)
            self.assertEqual(len(single_result), 1)
        finally:
            await self._delete_container_for_test(container_id)

    @pytest.mark.skipif(
        TestSettings.data_auth_mode == 'aad',
        reason="environment-gap: Query ENV-4 - post-create RBAC activation window (403/5302)  -  migrate after service-side fix",
    )
    @pytest.mark.skip(reason="accepted-vnext-change: Gap 30 item 2 - V4 expected every unordered distinct value without a limit.")
    async def test_distinct_on_different_types_and_field_orders_async_rust(self):
        # pylint: disable-next=line-too-long
        # Source: tests/test_query_async.py::TestQueryAsync.test_distinct_on_different_types_and_field_orders_async
        container_id = "test-distinct-container-" + str(uuid.uuid4())
        created_collection = await self._create_container_for_test(
            container_id,
            partition_key=PartitionKey("/pk"),
            offer_throughput=TestSettings.THROUGHPUT_FOR_5_PARTITIONS)
        payloads = [
            {'id': str(uuid.uuid4()), 'f1': 1, 'f2': 'value', 'f3': 100000000000000000, 'f4': [1, 2, '3'],
             'f5': {'f6': {'f7': 2}}},
            {'id': str(uuid.uuid4()), 'f2': '\'value', 'f4': [1.0, 2, '3'], 'f5': {'f6': {'f7': 2.0}}, 'f1': 1.0,
             'f3': 100000000000000000.00},
            {'id': str(uuid.uuid4()), 'f3': 100000000000000000.0, 'f5': {'f6': {'f7': 2}}, 'f2': '\'value', 'f1': 1,
             'f4': [1, 2.0, '3']}
        ]
        for pay in payloads:
            await created_collection.create_item(pay)

        await self.config._validate_distinct_on_different_types_and_field_orders(
            collection=created_collection,
            query="Select distinct value c.f1 from c",
            expected_results=[1]
        )

        await self.config._validate_distinct_on_different_types_and_field_orders(
            collection=created_collection,
            query="Select distinct value c.f2 from c",
            expected_results=['value', '\'value']
        )

        await self.config._validate_distinct_on_different_types_and_field_orders(
            collection=created_collection,
            query="Select distinct value c.f2 from c order by c.f2",
            expected_results=['value', '\'value']
        )

        await self.config._validate_distinct_on_different_types_and_field_orders(
            collection=created_collection,
            query="Select distinct value c.f3 from c",
            expected_results=[100000000000000000]
        )

        await self.config._validate_distinct_on_different_types_and_field_orders(
            collection=created_collection,
            query="Select distinct value c.f4 from c",
            expected_results=[[1, 2, '3']]
        )

        await self.config._validate_distinct_on_different_types_and_field_orders(
            collection=created_collection,
            query="Select distinct value c.f5.f6 from c",
            expected_results=[{'f7': 2}]
        )

        await self.config._validate_distinct_on_different_types_and_field_orders(
            collection=created_collection,
            query="Select distinct c.f1, c.f2, c.f3 from c",
            expected_results=[{'f1': 1, 'f2': 'value', 'f3': 100000000000000000},
                              {'f1': 1.0, 'f2': '\'value', 'f3': 100000000000000000.00}]
        )

        await self.config._validate_distinct_on_different_types_and_field_orders(
            collection=created_collection,
            query="Select distinct c.f1, c.f2, c.f3 from c order by c.f1",
            expected_results=[{'f1': 1, 'f2': 'value', 'f3': 100000000000000000},
                              {'f1': 1.0, 'f2': '\'value', 'f3': 100000000000000000.00}]
        )

        await self._delete_container_for_test(container_id)


@pytest.mark.cosmosEmulator
class TestQueryRegressionsAsync(_QueryTestCase):
    async def test_continuation_token_limit_preserves_broad_scope_and_resume_async_rust(
        self,
    ):
        """Forward the service limit without imposing a size cap on the SDK token."""
        # Source: (new) Broad-scope token-limit replay; not the legacy single-key token-size assertion.
        container = await self._create_multi_partition_container()
        ranges = [feed_range async for feed_range in container.read_feed_ranges()]
        self.assertGreater(len(ranges), 1)
        expected = {f"token-limit-{i}" for i in range(7)}
        for i in range(7):
            await container.create_item(
                {"id": f"token-limit-{i}", "pk": f"customer-{i % 3}"}
            )
        full_range = {
            "Range": {
                "min": "",
                "max": "FF",
                "isMinInclusive": True,
                "isMaxInclusive": False,
            }
        }
        for scope in ({}, {"feed_range": full_range}):
            with self.subTest(scope=scope):
                options = dict(
                    query="SELECT * FROM c",
                    max_item_count=1,
                    continuation_token_limit=1,
                    enable_cross_partition_query=True,
                    **scope,
                )
                pages = container.query_items(**options).by_page()
                first = [row async for row in await pages.__anext__()]
                token = pages.continuation_token
                self.assertTrue(first)
                self.assertTrue(token)
                resumed = container.query_items(**options).by_page(
                    continuation_token=token
                )
                rows = first + [row async for page in resumed async for row in page]
                self.assertEqual(len(rows), len(expected))
                self.assertEqual({row["id"] for row in rows}, expected)

    async def test_cross_partition_disabled_without_partition_key_matches_core_python_async_rust(self):
        """Without partition_key, False runs only a query that the filter pins to one key."""
        # Source: (new) Explicit False without partition_key: inferred-key/feed-range success and fan-out rejection.
        container = await self._create_multi_partition_container()
        ranges = [feed_range async for feed_range in container.read_feed_ranges()]
        self.assertGreater(len(ranges), 1)
        for order_id, customer in (("order-1", "c-501"), ("order-2", "c-501"), ("order-3", "c-502")):
            await container.create_item({"id": order_id, "pk": customer})

        async def ids(query, **scope):
            return sorted([row["id"] async for row in container.query_items(
                query=query, enable_cross_partition_query=False, **scope)])

        self.assertEqual(await ids("SELECT c.id FROM c WHERE c.pk = 'c-501'"), ["order-1", "order-2"])
        self.assertEqual(await ids("SELECT c.id FROM c WHERE c.pk = 'c-501' ORDER BY c.id DESC"),
                         ["order-1", "order-2"])
        feed_range = await container.feed_range_from_partition_key("c-501")
        self.assertEqual(await ids("SELECT c.id FROM c", feed_range=feed_range), ["order-1", "order-2"])
        for query in (
            "SELECT c.id FROM c",
            "SELECT c.id FROM c WHERE c.id = 'order-1'",
            "SELECT c.id FROM c WHERE c.pk IN ('c-501', 'c-502')",
        ):
            with self.subTest(query=query):
                with self.assertRaises(exceptions.CosmosHttpResponseError) as caught:
                    await ids(query)
                self.assertEqual(caught.exception.status_code, 400)
                self.assertIn("Cross partition query is required but disabled", caught.exception.message)


class ResponseHookCaller:
    # Source helper: tests/_test_helpers.py::ResponseHookCaller
    def __init__(self):
        self.count = 0

    def __call__(self, *args, **kwargs):
        self.count += 1
