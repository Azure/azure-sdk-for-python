# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

"""Service-backed split recovery with deterministic HTTP-boundary fault injection.

Range retirement and routing metadata are simulated; document pages, query plans,
and continuations come from the service. This does not induce a physical split.
Initialization expands parents into real ranges, including cascading splits.
Consumed-page recovery retires aliases for one real range, preserving its real
continuations. An empty-page transform defers real rows until the next response;
it never invents document data or continuation tokens.
The two-child consumed-page case merges one service page from each child into
a synthetic parent page. At the HTTP boundary, its continuation maps to each
child's saved service token; the SDK must pass the parent token to both children.
"""

import copy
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


class _SplitScenario:  # pylint: disable=too-many-instance-attributes
    parent_id = "900000"

    def __init__(
        self,
        ranges,
        after_page=False,
        start=0,
        cascading=False,
        empty_page=False,
        two_children=False,
        exhaust=False,
        status=StatusCodes.GONE,
        sub_status=SubStatusCodes.PARTITION_KEY_RANGE_GONE,
    ):
        self.ranges = ranges
        self.after_page = after_page
        self.start = start
        self.cascading = cascading
        self.empty_page = empty_page
        self.two_children = two_children
        self.exhaust = exhaust
        self.status = status
        self.sub_status = sub_status
        self.width = 2 if two_children else 1 if after_page or exhaust else 3 if cascading else 2
        self.aliases = {self.parent_id: self.width}
        self.retired = []
        self.requests = []
        self.faults = Counter()
        self.successful_pages = Counter()
        self.returned_rows = Counter()
        self.forwarded = {}
        self.metadata_refreshes = 0
        self.inbound_etag = None
        self.parent_page_rows = 0
        self.deferred_rows = []
        self.empty_checkpoint = None
        self.parent_checkpoint = None
        self.child_checkpoints = {}
        self.child_rows = {}

    def _metadata_ranges(self):
        ranges = [
            dict(
                target,
                parents=[alias for alias in self.retired if self.start <= index < self.start + self.aliases[alias]],
            )
            for index, target in enumerate(self.ranges)
        ]
        generation = len(self.retired)
        if self.exhaust or generation < (2 if self.cascading else 1):
            alias = str(int(self.parent_id) + generation)
            width = max(1, self.width - generation)
            self.aliases[alias] = width
            parent = dict(
                ranges[self.start],
                id=alias,
                maxExclusive=ranges[self.start + width - 1]["maxExclusive"],
                parents=list(self.retired),
            )
            ranges[self.start : self.start + width] = [parent]
        return ranges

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
        if self.two_children and range_id in self.child_checkpoints and token == self.parent_checkpoint:
            request.headers[HttpHeaders.Continuation] = self.child_checkpoints[range_id]
        if range_id in self.aliases and range_id not in self.retired:
            pages_before_retirement = 2 if self.empty_page and range_id == self.parent_id else 1
            if not self.after_page or (token and self.successful_pages[range_id] >= pages_before_retirement):
                self.retired.append(range_id)
            else:
                # The pre-retirement reader uses a real range's pages and tokens.
                self.forwarded[id(request)] = range_id
                request.headers[HttpHeaders.PartitionKeyRangeID] = self.ranges[self.start]["id"]
                if self.two_children:
                    request.headers[HttpHeaders.PageSize] = "1"

    def sibling_request(self, request):
        if not self.two_children or self.forwarded.get(id(request)) != self.parent_id:
            return None
        sibling = copy.deepcopy(request)
        sibling.headers[HttpHeaders.PartitionKeyRangeID] = self.ranges[self.start + 1]["id"]
        return sibling

    def combine_parent_pages(self, request, first, second, response_class):
        if first.status_code != 200 or second.status_code != 200:
            raise AssertionError("Both child service pages must succeed before retiring the parent")
        for target, response in zip(self.ranges[self.start : self.start + 2], (first, second)):
            token = response.headers.get(HttpHeaders.Continuation)
            if not token or not json.loads(response.body())["Documents"]:
                raise AssertionError("Each child must have a nonempty first page and a service continuation")
            self.child_checkpoints[target["id"]] = token
        self.parent_checkpoint = first.headers[HttpHeaders.Continuation]
        content = json.loads(first.body())
        sibling_rows = json.loads(second.body())["Documents"]
        content["Documents"] = sorted(content["Documents"] + sibling_rows, key=lambda row: row["payload"]["ordinal"])
        self.parent_page_rows += len(sibling_rows)
        content["_count"] = len(content["Documents"])
        response = response_class(request, 200, content)
        response.headers.update(first.headers)
        response.headers["x-ms-item-count"] = str(content["_count"])
        return response

    def is_retired_request(self, request):
        return request.headers.get(HttpHeaders.PartitionKeyRangeID) in self.retired

    def observe_page(self, request, response, response_class):
        range_id = request.headers.get(HttpHeaders.PartitionKeyRangeID)
        if range_id is None or response.status_code != 200:
            return response
        alias = self.forwarded.pop(id(request), None)
        content = json.loads(response.body())
        rows = content["Documents"]
        self.returned_rows[range_id] += len(rows)
        if self.two_children and self.retired and range_id in self.child_checkpoints:
            self.child_rows.setdefault(range_id, set()).update(row["payload"]["id"] for row in rows)
        if alias:
            self.successful_pages[alias] += 1
            if alias == self.parent_id:
                self.parent_page_rows += len(rows)
        if self.empty_page and alias == self.parent_id and self.successful_pages[alias] == 2:
            self.deferred_rows = rows
            self.empty_checkpoint = response.headers.get(HttpHeaders.Continuation)
            content["Documents"] = []
        elif self.deferred_rows and self.retired:
            content["Documents"] = self.deferred_rows + rows
            self.deferred_rows = []
        else:
            return response
        content["_count"] = len(content["Documents"])
        transformed = response_class(request, 200, content)
        transformed.headers.update(response.headers)
        transformed.headers["x-ms-item-count"] = str(content["_count"])
        return transformed

    def gone(self, request):
        self.faults[request.headers[HttpHeaders.PartitionKeyRangeID]] += 1
        return exceptions.CosmosHttpResponseError(
            status_code=self.status,
            sub_status=self.sub_status,
            message="Injected query failure.",
        )

    def assert_failure(self, test, error):
        test.assertEqual(error.status_code, self.status)
        test.assertEqual(error.sub_status, self.sub_status)
        if self.exhaust:
            test.assertEqual(list(self.faults.values()), [1, 1, 1, 1], "Split recovery must stop after three repairs")
            test.assertGreater(self.metadata_refreshes, 0)
        else:
            test.assertEqual(dict(self.faults), {self.parent_id: 1})
            test.assertEqual(self.metadata_refreshes, 0, "Unrelated failures must not initiate split repair")
        for alias in self.faults:
            test.assertEqual(sum(range_id == alias for range_id, _ in self.requests), 1)

    def metadata_response(self, request, response_class, original_response):
        if original_response.status_code not in (200, 304):
            return original_response
        etag = '"split-test-{}"'.format(len(self.retired))
        if self.retired:
            self.metadata_refreshes += 1
        response = response_class(request, 304 if self.inbound_etag == etag else 200, {})
        response.headers.update(original_response.headers)
        response.headers[HttpHeaders.ETag] = etag
        if response.status_code == 304:
            return response
        ranges = self._metadata_ranges()
        # Use the same response type as the framework's existing topology transforms.
        response = response_class(request, 200, {"PartitionKeyRanges": ranges, "_count": len(ranges)})
        response.headers.update(original_response.headers)
        response.headers[HttpHeaders.ETag] = etag
        return response

    def assert_recovery(self, test):
        test.assertEqual(len(self.faults), 2 if self.cascading else 1)
        test.assertTrue(all(count == 1 for count in self.faults.values()), "A retired-range error was retried")
        test.assertGreater(self.metadata_refreshes, 0, "Routing metadata refresh was not exercised")
        checkpoints = []
        for generation, alias in enumerate(self.retired):
            attempts = [token for range_id, token in self.requests if range_id == alias]
            successful = 2 if self.empty_page and generation == 0 else 1
            test.assertEqual(len(attempts), 1 + successful if self.after_page else 1)
            checkpoint = attempts[-1]
            if self.after_page:
                test.assertTrue(checkpoint, "The injected failure must occur on a continuation fetch")
                test.assertGreater(self.parent_page_rows, 0, "The parent must return records before retirement")
            else:
                test.assertIsNone(checkpoint)
            checkpoints.append(checkpoint)
            end = self.start + self.aliases[alias]
            if generation + 1 < len(self.retired):
                child = self.retired[generation + 1]
                replacements = [child] + [
                    target["id"] for target in self.ranges[self.start + self.aliases[child] : end]
                ]
            else:
                replacements = [target["id"] for target in self.ranges[self.start : end]]
            for target in replacements:
                tokens = [token for range_id, token in self.requests if range_id == target]
                test.assertTrue(tokens, "A replacement range was not queried")
                test.assertEqual(tokens[0], checkpoint)
        if self.after_page and self.cascading:
            test.assertNotEqual(checkpoints[0], checkpoints[1], "The replacement must advance its own checkpoint")
        if self.empty_page:
            attempts = [token for range_id, token in self.requests if range_id == self.parent_id]
            test.assertTrue(self.empty_checkpoint, "The empty page must have a real continuation")
            test.assertNotEqual(attempts[-2], self.empty_checkpoint)
            test.assertEqual(attempts[-1], self.empty_checkpoint)
            test.assertFalse(self.deferred_rows, "Deferred service rows were not delivered after the empty page")
        for index, target in enumerate(self.ranges):
            if not self.start <= index < self.start + self.width:
                starts = sum(range_id == target["id"] and not token for range_id, token in self.requests)
                test.assertEqual(starts, 1, "An unaffected range was restarted")


class _SplitTransport(FaultInjectionTransport):
    def __init__(self, scenario):
        super().__init__()
        self.scenario = scenario
        self.add_fault(scenario.is_retired_request, scenario.gone)
        self.add_response_transformation(
            lambda request: request.url.rstrip("/").endswith("/pkranges"),
            lambda request, inner: scenario.metadata_response(request, self.MockHttpResponse, inner()),
        )
        self.add_response_transformation(
            lambda request: request.method == "POST" and request.url.rstrip("/").endswith("/docs"),
            lambda request, inner: scenario.observe_page(request, inner(), self.MockHttpResponse),
        )

    def send(self, request, **kwargs):
        self.scenario.prepare_request(request)
        sibling = self.scenario.sibling_request(request)
        response = super().send(request, **kwargs)
        if sibling is not None:
            second = super().send(sibling, **kwargs)
            return self.scenario.combine_parent_pages(request, response, second, self.MockHttpResponse)
        return response


class _AsyncSplitTransport(FaultInjectionTransportAsync):
    def __init__(self, scenario):
        super().__init__()
        self.scenario = scenario
        self.add_fault(scenario.is_retired_request, self._gone)
        self.add_response_transformation(lambda request: request.url.rstrip("/").endswith("/pkranges"), self._metadata)
        self.add_response_transformation(
            lambda request: request.method == "POST" and request.url.rstrip("/").endswith("/docs"), self._page
        )

    async def _gone(self, request):
        return self.scenario.gone(request)

    async def _metadata(self, request, inner):
        return self.scenario.metadata_response(request, self.MockHttpResponse, await inner())

    async def _page(self, request, inner):
        return self.scenario.observe_page(request, await inner(), self.MockHttpResponse)

    async def send(self, request, **kwargs):
        self.scenario.prepare_request(request)
        sibling = self.scenario.sibling_request(request)
        response = await super().send(request, **kwargs)
        if sibling is not None:
            second = await super().send(sibling, **kwargs)
            return self.scenario.combine_parent_pages(request, response, second, self.MockHttpResponse)
        return response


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
            offer_throughput=31000,
        )
        cls.ranges = sorted(
            cls.container.client_connection._ReadPartitionKeyRanges(cls.container.container_link),
            key=lambda target: target["minInclusive"],
        )
        if len(cls.ranges) < 4:
            raise AssertionError("This test requires at least four physical ranges")
        partition_key = PartitionKey(path="/pk")
        cls.expected = [{"id": f"item-{index:03}", "ordinal": index} for index in range(max(120, 24 * len(cls.ranges)))]
        cls.excluded = []
        # Balance service data so every range has enough pages for continuation failures.
        for row in cls.expected:
            range_index = row["ordinal"] % len(cls.ranges)
            target = cls.ranges[range_index]
            for attempt in range(10000):
                pk = f"{row['id']}-{attempt}"
                epk = partition_key._get_effective_partition_key_string([pk])
                if target["minInclusive"] <= epk < target["maxExclusive"]:
                    break
            else:
                raise AssertionError("Could not generate a partition key in the required physical range")
            cls.container.create_item(dict(row, pk=pk))
            if range_index == 0:
                cls.excluded.append(row["id"])

    def recovery_cases(self):
        for ordered in (False, True):
            for after_page in (False, True):
                for take in (None, 40):
                    yield {"ordered": ordered, "take": take, "after_page": after_page}
            for start in (1, len(self.ranges) - 2):
                yield {"ordered": ordered, "start": start}
            for after_page in (False, True):
                yield {"ordered": ordered, "after_page": after_page, "cascading": True}
            yield {"ordered": ordered, "empty_child": True}
            yield {"ordered": ordered, "after_page": True, "empty_page": True}
        yield {"ordered": True, "take": 80, "after_page": True, "two_children": True}

    def query_case(self, case):
        options = dict(case)
        ordered = options.pop("ordered")
        take = options.pop("take", None)
        empty_child = options.pop("empty_child", False)
        scenario = _SplitScenario(self.ranges, **options)
        query = "SELECT " + (f"TOP {take} " if take else "") + "c.id, c.ordinal FROM c"
        parameters = None
        if empty_child:
            query += " WHERE NOT ARRAY_CONTAINS(@excluded, c.id)"
            parameters = [{"name": "@excluded", "value": self.excluded}]
        if ordered:
            query += " ORDER BY c.ordinal"
        return scenario, query, parameters

    def assert_results(self, rows, case, scenario):
        expected = [row for row in self.expected if not case.get("empty_child") or row["id"] not in self.excluded]
        take = case.get("take") or len(expected)
        self.assertEqual(len(rows), take)
        self.assertEqual(len(Counter(row["id"] for row in rows)), take)
        expected_by_id = {row["id"]: row for row in expected}
        for row in rows:
            self.assertEqual(row, expected_by_id[row["id"]])
        if case["ordered"]:
            self.assertEqual(rows, expected[:take])
        elif take == len(expected):
            self.assertCountEqual(rows, expected)
        if case.get("empty_child"):
            self.assertEqual(scenario.returned_rows[self.ranges[0]["id"]], 0)
        if case.get("two_children"):
            self.assertEqual(scenario.width, 2)
            self.assertTrue(scenario.parent_checkpoint)
            result_ids = [row["id"] for row in rows]
            self.assertEqual(result_ids, [row["id"] for row in expected[:take]])
            for target in self.ranges[scenario.start : scenario.start + 2]:
                child_id = target["id"]
                tokens = [token for range_id, token in scenario.requests if range_id == child_id]
                self.assertTrue(tokens, "Both children must be queried after the parent retires")
                self.assertEqual(tokens[0], scenario.parent_checkpoint)
                self.assertTrue(
                    scenario.child_rows.get(child_id, set()).intersection(result_ids),
                    "The ordered TOP result must include rows fetched after the split from each child",
                )
        scenario.assert_recovery(self)

    @staticmethod
    def failure_cases():
        return (
            {"exhaust": True},
            {"status": StatusCodes.BAD_REQUEST, "sub_status": 0},
            {"status": StatusCodes.GONE, "sub_status": 0},
        )


@pytest.mark.cosmosEmulator
class TestQuerySplitFaultInjection(_ServiceFixture):
    def test_query_recovers_from_range_retirement(self):
        for case in self.recovery_cases():
            with self.subTest(**case):
                scenario, query, parameters = self.query_case(case)
                with CosmosClient(self.host, self.key, transport=_SplitTransport(scenario)) as client:
                    client.client_connection._routing_map_provider.clear_cache()
                    container = client.get_database_client(self.database_id).get_container_client("items")
                    pages = container.query_items(
                        query, parameters=parameters, enable_cross_partition_query=True, max_item_count=7
                    ).by_page()
                    # Explicitly exercise the per-range pipeline even if the gateway can serve TOP.
                    pages._ex_context._create_execution_context_with_query_plan()
                    rows = [row for page in pages for row in page]
                self.assert_results(rows, case, scenario)

    def test_query_propagates_failures(self):
        for case in self.failure_cases():
            with self.subTest(**case):
                scenario = _SplitScenario(self.ranges, **case)
                with CosmosClient(self.host, self.key, transport=_SplitTransport(scenario)) as client:
                    client.client_connection._routing_map_provider.clear_cache()
                    container = client.get_database_client(self.database_id).get_container_client("items")
                    with self.assertRaises(exceptions.CosmosHttpResponseError) as raised:
                        pages = container.query_items("SELECT * FROM c", enable_cross_partition_query=True).by_page()
                        pages._ex_context._create_execution_context_with_query_plan()
                        _ = [row for page in pages for row in page]
                scenario.assert_failure(self, raised.exception)


@pytest.mark.cosmosEmulator
class TestQuerySplitFaultInjectionAsync(_ServiceFixture, unittest.IsolatedAsyncioTestCase):
    async def test_query_recovers_from_range_retirement_async(self):
        for case in self.recovery_cases():
            with self.subTest(**case):
                scenario, query, parameters = self.query_case(case)
                async with AsyncCosmosClient(self.host, self.key, transport=_AsyncSplitTransport(scenario)) as client:
                    client.client_connection._routing_map_provider.clear_cache()
                    container = client.get_database_client(self.database_id).get_container_client("items")
                    pages = container.query_items(query, parameters=parameters, max_item_count=7).by_page()
                    await pages._ex_context._create_execution_context_with_query_plan()
                    rows = []
                    async for page in pages:
                        rows.extend([row async for row in page])
                self.assert_results(rows, case, scenario)

    async def test_query_propagates_failures_async(self):
        for case in self.failure_cases():
            with self.subTest(**case):
                scenario = _SplitScenario(self.ranges, **case)
                async with AsyncCosmosClient(self.host, self.key, transport=_AsyncSplitTransport(scenario)) as client:
                    client.client_connection._routing_map_provider.clear_cache()
                    container = client.get_database_client(self.database_id).get_container_client("items")
                    with self.assertRaises(exceptions.CosmosHttpResponseError) as raised:
                        pages = container.query_items("SELECT * FROM c").by_page()
                        await pages._ex_context._create_execution_context_with_query_plan()
                        async for page in pages:
                            _ = [row async for row in page]
                scenario.assert_failure(self, raised.exception)
