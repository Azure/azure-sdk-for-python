# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

"""Service-backed split recovery with deterministic HTTP-boundary fault injection.

Range retirement and routing metadata are simulated; document pages, query plans,
and continuations come from the service. This does not induce a physical split.
Initialization expands one parent into two real ranges. Consumed-page recovery
retires an alias for one real range, preserving that range's real continuation.
"""

import json
import unittest
from collections import Counter

import pytest

import test_config
from _fault_injection_transport import FaultInjectionTransport
from _fault_injection_transport_async import FaultInjectionTransportAsync
from azure.cosmos import CosmosClient, PartitionKey, exceptions
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from azure.cosmos.http_constants import HttpHeaders, StatusCodes, SubStatusCodes


class _SplitScenario:
    parent_id = "900000"

    def __init__(self, ranges, after_page):
        self.ranges = ranges
        self.after_page = after_page
        self.retired = False
        self.requests = []
        self.fault_count = 0
        self.metadata_refreshes = 0
        self.inbound_etag = None
        self.parent_page_rows = 0

    def prepare_request(self, request):
        if request.url.rstrip("/").endswith("/pkranges"):
            # Synthetic ETags belong only to the injected metadata view.
            self.inbound_etag = request.headers.pop(HttpHeaders.IfNoneMatch, None)
            return
        range_id = request.headers.get(HttpHeaders.PartitionKeyRangeID)
        if request.method != "POST" or not request.url.rstrip("/").endswith("/docs") or range_id is None:
            return
        token = request.headers.get(HttpHeaders.Continuation)
        self.requests.append((range_id, token))
        if range_id == self.parent_id:
            if not self.after_page or token:
                self.retired = True
            else:
                # The pre-retirement reader uses a real range's pages and tokens.
                request.headers[HttpHeaders.PartitionKeyRangeID] = self.ranges[0]["id"]

    def is_retired_request(self, request):
        return self.retired and request.headers.get(HttpHeaders.PartitionKeyRangeID) == self.parent_id

    def observe_page(self, request, response):
        if self.after_page and not self.retired:
            if request.headers.get(HttpHeaders.PartitionKeyRangeID) == self.ranges[0]["id"]:
                self.parent_page_rows += len(json.loads(response.body()).get("Documents", []))
        return response

    def gone(self):
        self.fault_count += 1
        return exceptions.CosmosHttpResponseError(
            status_code=StatusCodes.GONE,
            sub_status=SubStatusCodes.PARTITION_KEY_RANGE_GONE,
            message="Injected partition range retirement.",
        )

    def metadata_response(self, request, response_class, original_response):
        if original_response.status_code not in (200, 304):
            return original_response
        etag = '"split-test-{}"'.format(int(self.retired))
        if self.retired:
            self.metadata_refreshes += 1
        response = response_class(request, 304 if self.inbound_etag == etag else 200, {})
        response.headers.update(original_response.headers)
        response.headers[HttpHeaders.ETag] = etag
        if response.status_code == 304:
            return response
        count = 1 if self.after_page else 2
        if self.retired:
            ranges = [
                dict(target, parents=[self.parent_id]) if index < count else dict(target)
                for index, target in enumerate(self.ranges)
            ]
        else:
            parent = dict(
                self.ranges[0],
                id=self.parent_id,
                maxExclusive=self.ranges[count - 1]["maxExclusive"],
                parents=[],
            )
            ranges = [parent] + self.ranges[count:]
        # Use the same response type as the framework's existing topology transforms.
        response = response_class(request, 200, {"PartitionKeyRanges": ranges, "_count": len(ranges)})
        response.headers.update(original_response.headers)
        response.headers[HttpHeaders.ETag] = etag
        return response

    def assert_recovery(self, test):
        test.assertEqual(self.fault_count, 1, "The retired-range error must not be retried")
        test.assertGreater(self.metadata_refreshes, 0, "Routing metadata refresh was not exercised")
        attempts = [(r, token) for r, token in self.requests if r == self.parent_id]
        test.assertEqual(len(attempts), 2 if self.after_page else 1)
        checkpoint = attempts[-1][1]
        if self.after_page:
            test.assertTrue(checkpoint, "The injected failure must occur on a continuation fetch")
            test.assertGreater(self.parent_page_rows, 0, "The parent must return records before retirement")
        else:
            test.assertIsNone(checkpoint)
        replacements = self.ranges[: 1 if self.after_page else 2]
        for target in replacements:
            tokens = [token for range_id, token in self.requests if range_id == target["id"]]
            test.assertTrue(tokens, "A replacement range was not queried")
            test.assertEqual(tokens[0], checkpoint)
        for target in self.ranges[len(replacements) :]:
            starts = sum(range_id == target["id"] and not token for range_id, token in self.requests)
            test.assertEqual(starts, 1, "An unaffected range was restarted")


class _SplitTransport(FaultInjectionTransport):
    def __init__(self, scenario):
        super().__init__()
        self.scenario = scenario
        self.add_fault(scenario.is_retired_request, lambda request: scenario.gone())
        self.add_response_transformation(
            lambda request: request.url.rstrip("/").endswith("/pkranges"),
            lambda request, inner: scenario.metadata_response(request, self.MockHttpResponse, inner()),
        )
        self.add_response_transformation(
            lambda request: request.method == "POST" and request.url.rstrip("/").endswith("/docs"),
            lambda request, inner: scenario.observe_page(request, inner()),
        )

    def send(self, request, **kwargs):
        self.scenario.prepare_request(request)
        return super().send(request, **kwargs)


class _AsyncSplitTransport(FaultInjectionTransportAsync):
    def __init__(self, scenario):
        super().__init__()
        self.scenario = scenario
        self.add_fault(scenario.is_retired_request, self._gone)
        self.add_response_transformation(lambda request: request.url.rstrip("/").endswith("/pkranges"), self._metadata)
        self.add_response_transformation(
            lambda request: request.method == "POST" and request.url.rstrip("/").endswith("/docs"), self._page
        )

    async def _gone(self, _request):
        return self.scenario.gone()

    async def _metadata(self, request, inner):
        return self.scenario.metadata_response(request, self.MockHttpResponse, await inner())

    async def _page(self, request, inner):
        return self.scenario.observe_page(request, await inner())

    async def send(self, request, **kwargs):
        self.scenario.prepare_request(request)
        return await super().send(request, **kwargs)


class _ServiceFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.host = test_config.TestConfig.host
        cls.key = test_config.TestConfig.masterKey
        cls.management = CosmosClient(cls.host, cls.key)
        cls.addClassCleanup(cls.management.close)
        cls.database_id = test_config.unique_database_id("query-split-fi")
        database = test_config.retry_control_plane(cls.management.create_database, cls.database_id)
        cls.addClassCleanup(test_config.retry_control_plane, cls.management.delete_database, cls.database_id)
        cls.container = test_config.retry_control_plane(
            database.create_container,
            id="items",
            partition_key=PartitionKey(path="/pk"),
            offer_throughput=21000,
        )
        cls.expected = [{"id": f"item-{index:03}", "ordinal": index} for index in range(90)]
        for row in cls.expected:
            cls.container.create_item(dict(row, pk=row["id"]))
        cls.ranges = sorted(
            cls.container.client_connection._ReadPartitionKeyRanges(cls.container.container_link),
            key=lambda target: target["minInclusive"],
        )
        if len(cls.ranges) < 3:
            raise AssertionError("This test requires at least three physical ranges")

    def assert_results(self, rows, ordered, take):
        self.assertEqual(len(rows), take)
        self.assertEqual(len(Counter(row["id"] for row in rows)), take)
        expected_by_id = {row["id"]: row for row in self.expected}
        for row in rows:
            self.assertEqual(row, expected_by_id[row["id"]])
        if ordered:
            self.assertEqual(rows, self.expected[:take])
        elif take == len(self.expected):
            self.assertCountEqual(rows, self.expected)


@pytest.mark.cosmosEmulator
class TestQuerySplitFaultInjection(_ServiceFixture):
    def test_query_recovers_from_range_retirement(self):
        for after_page in (False, True):
            for ordered in (False, True):
                for take in (40, len(self.expected)):
                    with self.subTest(after_page=after_page, ordered=ordered, take=take):
                        scenario = _SplitScenario(self.ranges, after_page)
                        with CosmosClient(self.host, self.key, transport=_SplitTransport(scenario)) as client:
                            client.client_connection._routing_map_provider.clear_cache()
                            container = client.get_database_client(self.database_id).get_container_client("items")
                            query = f"SELECT TOP {take} c.id, c.ordinal FROM c"
                            if ordered:
                                query += " ORDER BY c.ordinal"
                            pages = container.query_items(
                                query, enable_cross_partition_query=True, max_item_count=7
                            ).by_page()
                            # Explicitly exercise the per-range pipeline even if the gateway can serve TOP.
                            pages._ex_context._create_execution_context_with_query_plan()
                            rows = [row for page in pages for row in page]
                        self.assert_results(rows, ordered, take)
                        scenario.assert_recovery(self)


@pytest.mark.cosmosEmulator
class TestQuerySplitFaultInjectionAsync(_ServiceFixture, unittest.IsolatedAsyncioTestCase):
    async def test_query_recovers_from_range_retirement_async(self):
        for after_page in (False, True):
            for ordered in (False, True):
                for take in (40, len(self.expected)):
                    with self.subTest(after_page=after_page, ordered=ordered, take=take):
                        scenario = _SplitScenario(self.ranges, after_page)
                        async with AsyncCosmosClient(
                            self.host, self.key, transport=_AsyncSplitTransport(scenario)
                        ) as client:
                            client.client_connection._routing_map_provider.clear_cache()
                            container = client.get_database_client(self.database_id).get_container_client("items")
                            query = f"SELECT TOP {take} c.id, c.ordinal FROM c"
                            if ordered:
                                query += " ORDER BY c.ordinal"
                            pages = container.query_items(query, max_item_count=7).by_page()
                            await pages._ex_context._create_execution_context_with_query_plan()
                            rows = []
                            async for page in pages:
                                rows.extend([row async for row in page])
                        self.assert_results(rows, ordered, take)
                        scenario.assert_recovery(self)
