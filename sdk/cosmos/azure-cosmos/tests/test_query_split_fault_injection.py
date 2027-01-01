# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

"""Service-backed topology recovery with deterministic HTTP-boundary fault injection.

Range retirement and routing metadata are simulated; document pages, query plans,
and continuations come from the service. This does not induce a physical split.
Initialization expands parents into real ranges, including cascading splits.
Consumed-page recovery retires aliases for one real range, preserving its real
continuations. An empty-page transform defers real rows until the next response;
it never invents document data or continuation tokens.
The two-child consumed-page case merges one service page from each child into
a synthetic parent page. At the HTTP boundary, its continuation maps to each
child's saved service token; the SDK must pass the parent token to both children.
Merge cases divide one real partition into logical aliases, then retire them
into that real partition. Bounds and independent service continuations must
survive recovery. This proves EPK-scoped requests, not native merge-token acceptance.
"""

import asyncio
import copy
import json
import time
import unittest
from collections import Counter

import pytest

import test_config
from _fault_injection_transport import FaultInjectionTransport
from _fault_injection_transport_async import FaultInjectionTransportAsync
from azure.cosmos import CosmosClient, PartitionKey, exceptions
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from azure.cosmos._constants import TimeoutScope, _Constants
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
        stale_refreshes=0,
        permanent_stale=False,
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
        self.stale_refreshes = stale_refreshes
        self.permanent_stale = permanent_stale
        self.status = status
        self.sub_status = sub_status
        self.width = 2 if two_children else 1 if after_page or exhaust else 3 if cascading else 2
        self.aliases = {self.parent_id: self.width}
        self.retired = []
        self.requests = []
        self.faults = Counter()
        self.successful_pages = Counter()
        self.successful_starts = Counter()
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
        generation = 0 if self._stale_metadata() else len(self.retired)
        if self.exhaust or generation < (2 if self.cascading else 1):
            alias = str(int(self.parent_id) + generation)
            width = max(1, self.width - generation)
            self.aliases[alias] = width
            parent = dict(
                ranges[self.start],
                id=alias,
                maxExclusive=ranges[self.start + width - 1]["maxExclusive"],
                parents=list(self.retired[:generation]),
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
        if not request.headers.get(HttpHeaders.Continuation):
            self.successful_starts[alias or range_id] += 1
        content = json.loads(response.body())
        rows = content["Documents"]
        self.returned_rows[range_id] += len(rows)
        if self.two_children and self.retired and range_id in self.child_checkpoints:
            self.child_rows.setdefault(range_id, set()).update(row["payload"]["id"] for row in rows)
        if alias:
            self.successful_pages[alias] += 1
            if alias == self.parent_id:
                self.parent_page_rows += len(rows)
                if self.successful_pages[alias] == 1:
                    self.parent_checkpoint = response.headers.get(HttpHeaders.Continuation)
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
        elif self.permanent_stale:
            test.assertGreater(self.metadata_refreshes, 4)
            test.assertLessEqual(sum(self.faults.values()), 7, "Stale routing recovery must be bounded")
            test.assertEqual(set(self.faults), {self.parent_id})
            return
        else:
            test.assertEqual(dict(self.faults), {self.parent_id: 1})
            test.assertEqual(self.metadata_refreshes, 0, "Unrelated failures must not initiate split repair")
        for alias in self.faults:
            test.assertEqual(sum(range_id == alias for range_id, _ in self.requests), 1)

    def metadata_response(self, request, response_class, original_response):
        if original_response.status_code not in (200, 304):
            return original_response
        if self.retired:
            self.metadata_refreshes += 1
        stale = self._stale_metadata()
        etag = '"split-test-{}"'.format(0 if stale else len(self.retired))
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

    def _stale_metadata(self):
        # A refresh may read multiple /pkranges pages, including a terminal 304.
        # Keep every page stale through four complete producer-failure cycles.
        return self.permanent_stale or self.faults[self.parent_id] <= self.stale_refreshes

    def assert_recovery(self, test):
        test.assertEqual(len(self.faults), 2 if self.cascading else 1)
        if self.stale_refreshes:
            test.assertGreater(self.metadata_refreshes, self.stale_refreshes)
        else:
            test.assertTrue(all(count == 1 for count in self.faults.values()), "A retired-range error was retried")
        test.assertGreater(self.metadata_refreshes, 0, "Routing metadata refresh was not exercised")
        checkpoints = []
        for generation, alias in enumerate(self.retired):
            attempts = [token for range_id, token in self.requests if range_id == alias]
            successful = 2 if self.empty_page and generation == 0 else 1
            if not self.stale_refreshes:
                if self.after_page:
                    test.assertEqual(self.successful_pages[alias], successful)
                else:
                    test.assertEqual(len(attempts), 1)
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
            test.assertNotEqual(self.parent_checkpoint, self.empty_checkpoint)
            test.assertEqual(attempts[-1], self.empty_checkpoint)
            test.assertFalse(self.deferred_rows, "Deferred service rows were not delivered after the empty page")
        for index, target in enumerate(self.ranges):
            if not self.start <= index < self.start + self.width:
                # HTTP retries without a successful page are not producer restarts.
                starts = self.successful_starts[target["id"]]
                test.assertEqual(starts, 1, "An unaffected range was restarted")


class _MergeScenario(_SplitScenario):
    """Expose logical children of one service partition, then merge and optionally split again."""

    def __init__(self, ranges, boundary, after_page=False, cascading=False, repeat_merge=False, start=0, scoped=False):
        super().__init__(ranges, after_page=after_page, cascading=cascading)
        target = ranges[start]
        self.ranges = [target] + [item for item in ranges if item["id"] != target["id"]]
        self.initial = [
            dict(target, id="910000", maxExclusive=boundary),
            dict(target, id="910001", minInclusive=boundary),
        ]
        self.alias_ranges = {item["id"]: item for item in self.initial}
        self.bound_requests = []
        self.checkpoints = {}
        self.generation = 0
        self.failed_requests = set()
        self.repeat_merge = repeat_merge
        self.failed_checkpoints = []
        self.scoped = scoped

    def _metadata_ranges(self):
        target = self.ranges[0]
        if not self.retired:
            return self.initial + self.ranges[1:]
        merged = dict(target, parents=[item["id"] for item in self.initial])
        if self.generation == 3:
            merged = dict(target, id="930000", parents=["920000", "920001"])
            self.alias_ranges[merged["id"]] = merged
            return [merged] + self.ranges[1:]
        if self.cascading and self.generation >= 2:
            # A different split boundary forces intersection, not just reuse of
            # physical children or of the retired producer's complete interval.
            boundary = self.initial[1]["minInclusive"] + "80"
            children = [
                dict(merged, id="920000", maxExclusive=boundary, parents=[target["id"]]),
                dict(merged, id="920001", minInclusive=boundary, parents=[target["id"]]),
            ]
            self.alias_ranges.update((item["id"], item) for item in children)
            return children + self.ranges[1:]
        return [merged] + self.ranges[1:]

    def prepare_request(self, request):
        self.failed_requests.discard(id(request))
        if len(self.bound_requests) > 200:
            raise AssertionError("Merge recovery made no bounded progress")
        if request.url.rstrip("/").endswith("/pkranges"):
            self.inbound_etag = request.headers.pop(HttpHeaders.IfNoneMatch, None)
            return
        range_id = request.headers.get(HttpHeaders.PartitionKeyRangeID)
        if request.method != "POST" or not request.url.rstrip("/").endswith("/docs") or range_id is None:
            return
        token = request.headers.get(HttpHeaders.Continuation)
        lower = request.headers.get(HttpHeaders.StartEpkString)
        upper = request.headers.get(HttpHeaders.EndEpkString)
        self.requests.append((range_id, token))
        self.bound_requests.append((range_id, token, lower, upper))
        if self.repeat_merge and range_id.startswith("92") and token and self.generation == 2:
            self.generation = 3
            self.retired.extend(["920000", "920001"])
        if range_id in self.retired:
            self.failed_requests.add(id(request))
            self.failed_checkpoints.append((range_id, token, lower, upper))
            return
        if range_id in {item["id"] for item in self.initial}:
            if not self.after_page or token:
                if range_id not in self.retired:
                    self.retired.append(range_id)
                self.generation = max(self.generation, 1)
                self.checkpoints[range_id] = token
                self.failed_requests.add(id(request))
                self.failed_checkpoints.append((range_id, token, lower, upper))
                return
        elif range_id == self.ranges[0]["id"] and self.cascading and self.generation == 1:
            self.retired.append(range_id)
            self.generation = 2
            self.failed_requests.add(id(request))
            self.failed_checkpoints.append((range_id, token, lower, upper))
            return
        if range_id in self.alias_ranges:
            target = self.alias_ranges[range_id]
            request.headers[HttpHeaders.PartitionKeyRangeID] = self.ranges[0]["id"]
            request.headers[HttpHeaders.StartEpkString] = max(lower or "", target["minInclusive"])
            request.headers[HttpHeaders.EndEpkString] = min(upper or "FF", target["maxExclusive"])
            request.headers[HttpHeaders.ReadFeedKeyType] = "EffectivePartitionKeyRange"
            if self.repeat_merge and range_id.startswith("92"):
                request.headers[HttpHeaders.PageSize] = "1"

    def is_retired_request(self, request):
        return id(request) in self.failed_requests

    def metadata_response(self, request, response_class, original_response):
        if original_response.status_code not in (200, 304):
            return original_response
        if self.retired:
            self.metadata_refreshes += 1
        etag = '"merge-test-{}"'.format(self.generation)
        if self.inbound_etag == etag:
            response = response_class(request, 304, {})
            response.headers.update(original_response.headers)
            response.headers[HttpHeaders.ETag] = etag
            return response
        ranges = self._metadata_ranges()
        response = response_class(request, 200, {"PartitionKeyRanges": ranges, "_count": len(ranges)})
        response.headers.update(original_response.headers)
        response.headers[HttpHeaders.ETag] = etag
        return response

    def assert_recovery(self, test):
        test.assertEqual(set(self.checkpoints), {item["id"] for item in self.initial})
        if self.after_page:
            test.assertTrue(all(self.checkpoints.values()))
            test.assertEqual(len(set(self.checkpoints.values())), 2, "Each logical range needs its own checkpoint")
        merged_requests = [entry for entry in self.bound_requests if entry[0] == self.ranges[0]["id"]]
        test.assertTrue(merged_requests)
        logical_bounds = {(item["minInclusive"], item["maxExclusive"]) for item in self.initial}
        for _, _, lower, upper in merged_requests:
            test.assertIn((lower, upper), logical_bounds, "Every merged request must keep its logical scope")
        for original in self.initial:
            matches = [
                entry for entry in merged_requests if entry[2:] == (original["minInclusive"], original["maxExclusive"])
            ]
            if not self.cascading or matches:
                test.assertTrue(matches, "Merged requests must retain both original logical EPK intervals")
                test.assertEqual(matches[0][1], self.checkpoints[original["id"]])
        if self.cascading:
            boundary = self.initial[1]["minInclusive"] + "80"
            expected = {
                ("920000", self.initial[0]["minInclusive"], self.initial[0]["maxExclusive"]),
                ("920000", self.initial[1]["minInclusive"], boundary),
                ("920001", boundary, self.ranges[0]["maxExclusive"]),
            }
            observed = {(rid, lower, upper) for rid, _, lower, upper in self.bound_requests if rid.startswith("92")}
            if self.repeat_merge:
                test.assertTrue(observed)
                test.assertTrue(observed.issubset(expected))
                final = [entry for entry in self.bound_requests if entry[0] == "930000"]
                test.assertTrue(final, "A second merge must be exercised after consuming split-child pages")
                for _, _, lower, upper in final:
                    test.assertIsNotNone(lower)
                    test.assertIsNotNone(upper)
                    test.assertTrue(any(start <= lower < upper <= end for start, end in logical_bounds))
                for rid, token, lower, upper in self.failed_checkpoints:
                    if rid.startswith("92") and (lower, upper) in {entry[2:] for entry in final}:
                        resumed = next(entry for entry in final if entry[2:] == (lower, upper))
                        test.assertEqual(resumed[1], token)
            else:
                test.assertEqual(observed, expected)
        for target in self.ranges[1:]:
            starts = self.successful_starts[target["id"]]
            if not self.scoped or starts:
                test.assertEqual(starts, 1, "An unaffected sibling was restarted")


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
        headers = dict(request.headers)
        try:
            self.scenario.prepare_request(request)
            sibling = self.scenario.sibling_request(request)
            response = super().send(request, **kwargs)
            if sibling is not None:
                second = super().send(sibling, **kwargs)
                return self.scenario.combine_parent_pages(request, response, second, self.MockHttpResponse)
            return response
        finally:
            # Pipeline retries must see the SDK's routing, not a prior alias rewrite.
            request.headers.clear()
            request.headers.update(headers)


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
        headers = dict(request.headers)
        try:
            self.scenario.prepare_request(request)
            sibling = self.scenario.sibling_request(request)
            response = await super().send(request, **kwargs)
            if sibling is not None:
                second = await super().send(sibling, **kwargs)
                return self.scenario.combine_parent_pages(request, response, second, self.MockHttpResponse)
            return response
        finally:
            request.headers.clear()
            request.headers.update(headers)


class _ServiceFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.host = test_config.TestConfig.host
        cls.key = test_config.TestConfig.masterKey
        cls.management = CosmosClient(cls.host, cls.key)
        cls.addClassCleanup(cls.management.close)
        cls.database_id = test_config.unique_database_id("query-split-fi")
        cls.addClassCleanup(cls.cleanup_database)
        database = test_config.retry_control_plane(cls.management.create_database, cls.database_id)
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
        range_keys = [[] for _ in cls.ranges]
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
            range_keys[range_index].append((epk, pk, row["id"]))
            if range_index == 0:
                cls.excluded.append(row["id"])
        cls.merge_boundaries = [sorted(keys)[len(keys) // 2][0] for keys in range_keys]
        scoped = [min(range_keys[0]), max(range_keys[0]), range_keys[1][0]]
        cls.scoped_keys = [key for _, key, _ in scoped]
        cls.scoped_ids = {row_id for _, _, row_id in scoped}

    @classmethod
    def cleanup_database(cls):
        try:
            test_config.retry_control_plane(cls.management.delete_database, cls.database_id)
        except exceptions.CosmosResourceNotFoundError:
            pass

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
        for ordered in (False, True):
            yield {"ordered": ordered, "stale_refreshes": 4}
            for after_page in (False, True):
                yield {"ordered": ordered, "after_page": after_page, "merge": True}
            yield {"ordered": ordered, "after_page": True, "merge": True, "cascading": True, "take": 80}
        yield {"ordered": True, "after_page": True, "merge": True, "cascading": True, "repeat_merge": True}
        yield {"ordered": True, "after_page": True, "merge": True, "start": len(self.ranges) - 1}
        yield {"ordered": True, "merge": True, "scoped": True}
        yield {"ordered": True, "after_page": True, "merge": True, "offset": 7, "limit": len(self.expected) - 14}

    def query_case(self, case):
        options = dict(case)
        ordered = options.pop("ordered")
        take = options.pop("take", None)
        offset = options.pop("offset", None)
        limit = options.pop("limit", None)
        empty_child = options.pop("empty_child", False)
        merge = options.pop("merge", False)
        scenario = (
            _MergeScenario(self.ranges, self.merge_boundaries[options.get("start", 0)], **options)
            if merge
            else _SplitScenario(self.ranges, **options)
        )
        query = "SELECT " + (f"TOP {take} " if take else "") + "c.id, c.ordinal FROM c"
        parameters = None
        if empty_child:
            query += " WHERE NOT ARRAY_CONTAINS(@excluded, c.id)"
            parameters = [{"name": "@excluded", "value": self.excluded}]
        if case.get("scoped"):
            query += " WHERE c.pk IN (@left, @right, @sibling)"
            parameters = [
                {"name": name, "value": key} for name, key in zip(("@left", "@right", "@sibling"), self.scoped_keys)
            ]
        if ordered:
            query += " ORDER BY c.ordinal"
        if offset is not None:
            query += f" OFFSET {offset} LIMIT {limit}"
        return scenario, query, parameters

    def assert_results(self, rows, case, scenario):
        expected = [row for row in self.expected if not case.get("empty_child") or row["id"] not in self.excluded]
        if case.get("scoped"):
            expected = [row for row in expected if row["id"] in self.scoped_ids]
        take = case.get("take") or len(expected)
        offset = case.get("offset", 0)
        take = case.get("limit", take)
        self.assertEqual(len(rows), take)
        self.assertEqual(len(Counter(row["id"] for row in rows)), take)
        expected_by_id = {row["id"]: row for row in expected}
        for row in rows:
            self.assertEqual(row, expected_by_id[row["id"]])
        if case["ordered"]:
            self.assertEqual(rows, expected[offset : offset + take])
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
            {"permanent_stale": True},
            {"status": StatusCodes.BAD_REQUEST, "sub_status": 0},
            {"status": StatusCodes.GONE, "sub_status": 0},
        )


def _extract_search_response_documents(response):
    """Extract service query rows without assuming a vector or hybrid payload layout."""
    body = response.body()
    if not body:
        raise AssertionError("A successful search response must contain a JSON body")
    content = json.loads(body)
    documents = content.get("Documents")
    if not isinstance(documents, list):
        raise AssertionError("A successful search response must contain a Documents array")
    return documents


class _SearchSplitScenario(_SplitScenario):
    """Search-specific phase tracking over real service response pages."""

    def __init__(self, ranges, phase="statistics", **kwargs):
        super().__init__(ranges, **kwargs)
        self.phase = phase
        if phase == "component":
            # Keep the completed statistics query identical to the service baseline.
            self.width = 1
            self.aliases[self.parent_id] = 1
            self.after_page = True
        self.statistics_ranges = set()
        self.request_phases = {}
        self.scoped_requests = []
        self.fault_phases = []

    def _request_phase(self):
        if self.phase == "component" and self.statistics_ranges == {
            target["id"] for target in self.ranges
        }:
            return "component"
        return "statistics"

    def prepare_request(self, request):
        is_query = request.method == "POST" and request.url.rstrip("/").endswith("/docs")
        range_id = request.headers.get(HttpHeaders.PartitionKeyRangeID) if is_query else None
        phase = self._request_phase()
        if is_query:
            self.request_phases[id(request)] = phase
            self.scoped_requests.append(
                (
                    range_id,
                    phase,
                    request.headers.get(HttpHeaders.StartEpkString),
                    request.headers.get(HttpHeaders.EndEpkString),
                )
            )
        super().prepare_request(request)

    def observe_page(self, request, response, response_class):
        if response.status_code == StatusCodes.OK:
            range_id = request.headers.get(HttpHeaders.PartitionKeyRangeID)
            if any(
                "documentCount" in row and "fullTextStatistics" in row
                for row in _extract_search_response_documents(response)
                if isinstance(row, dict)
            ):
                self.statistics_ranges.add(range_id)
        return super().observe_page(request, response, response_class)

    def gone(self, request):
        self.fault_phases.append(self.request_phases.get(id(request), "unknown"))
        return super().gone(request)

    def assert_search_recovery(self, test):
        test.assertEqual(len(self.faults), 2 if self.cascading else 1)
        test.assertTrue(all(count == 1 for count in self.faults.values()))
        test.assertGreater(self.metadata_refreshes, 0)
        if self.phase == "statistics":
            for alias in self.retired:
                test.assertEqual(
                    self.successful_pages[alias],
                    0,
                    "A statistics-phase fault must precede the failed range's first page",
                )
        else:
            test.assertIn("component", self.fault_phases)
            test.assertEqual(
                self.statistics_ranges,
                {target["id"] for target in self.ranges},
                "The global statistics phase must complete before component recovery",
            )
            test.assertGreater(
                self.successful_pages[self.parent_id],
                0,
                "The component phase must return one successful page before retirement",
            )
            test.assertTrue(
                self.parent_checkpoint,
                "The component retry must retain the successful page continuation",
            )

        for alias in self.retired:
            test.assertEqual(
                sum(range_id == alias for range_id, _ in self.requests),
                1,
                "A retired logical range must fault only once",
            )
        for generation, alias in enumerate(self.retired):
            end = self.start + self.aliases[alias]
            if generation + 1 < len(self.retired):
                child = self.retired[generation + 1]
                replacements = [child] + [
                    target["id"] for target in self.ranges[self.start + self.aliases[child] : end]
                ]
            else:
                replacements = [target["id"] for target in self.ranges[self.start : end]]
            for target in replacements:
                test.assertTrue(
                    any(range_id == target for range_id, _ in self.requests),
                    "A replacement range was not queried",
                )

    def assert_component_scope(self, test):
        failed_scopes = {
            (lower, upper)
            for range_id, phase, lower, upper in self.scoped_requests
            if range_id == self.parent_id and phase == "component"
        }
        replacement_id = self.ranges[self.start]["id"]
        replacement_scopes = {
            (lower, upper)
            for range_id, phase, lower, upper in self.scoped_requests
            if range_id == replacement_id and phase == "component"
        }
        test.assertTrue(failed_scopes)
        test.assertTrue(all(lower is not None and upper is not None for lower, upper in failed_scopes))
        test.assertTrue(
            failed_scopes.intersection(replacement_scopes),
            "The replacement component request must retain the failed producer's EPK scope",
        )


class _SyntheticSearchResponse:
    def __init__(self, rows, continuation=None):
        self.status_code = StatusCodes.OK
        self.headers = {}
        if continuation is not None:
            self.headers[HttpHeaders.Continuation] = continuation
        self._body = json.dumps({"Documents": rows, "_count": len(rows)})

    def body(self):
        return self._body


class _SyntheticRequest:
    def __init__(self, range_id, continuation=None):
        self.url = "https://localhost:8081/dbs/db/colls/search-items/docs"
        self.method = "POST"
        self.headers = {HttpHeaders.PartitionKeyRangeID: range_id}
        if continuation is not None:
            self.headers[HttpHeaders.Continuation] = continuation


class TestSearchSplitScenarioStateTransition(unittest.TestCase):
    def test_component_failure_occurs_after_successful_page_sync(self):
        ranges = [
            {"id": "900001", "minInclusive": "00", "maxExclusive": "20"},
            {"id": "900002", "minInclusive": "20", "maxExclusive": "40"},
            {"id": "900003", "minInclusive": "40", "maxExclusive": "60"},
            {"id": "900004", "minInclusive": "60", "maxExclusive": "80"},
        ]
        scenario = _SearchSplitScenario(ranges, phase="component", start=1)
        scenario.statistics_ranges = {target["id"] for target in ranges}

        first_request = _SyntheticRequest(scenario.parent_id)
        scenario.prepare_request(first_request)

        self.assertEqual(
            first_request.headers[HttpHeaders.PartitionKeyRangeID],
            ranges[1]["id"],
            "The first component request must reach the real range before retirement",
        )
        self.assertFalse(
            scenario.is_retired_request(first_request),
            "The first component request must not be faulted before a successful page",
        )

        first_page = _SyntheticSearchResponse(
            [{"payload": {"id": "search-result-1"}}],
            continuation="component-page-checkpoint",
        )
        returned_page = scenario.observe_page(
            first_request,
            first_page,
            lambda request, status_code, content: first_page,
        )
        self.assertIs(returned_page, first_page)
        self.assertEqual(scenario.successful_pages[scenario.parent_id], 1)
        self.assertEqual(
            scenario.parent_checkpoint,
            "component-page-checkpoint",
        )

        second_request = _SyntheticRequest(
            scenario.parent_id,
            continuation="component-page-checkpoint",
        )
        scenario.prepare_request(second_request)

        self.assertTrue(
            scenario.is_retired_request(second_request),
            "The continuation request must be marked retired before gone() injection",
        )
        error = scenario.gone(second_request)
        self.assertEqual(error.status_code, StatusCodes.GONE)
        self.assertEqual(
            error.sub_status,
            SubStatusCodes.PARTITION_KEY_RANGE_GONE,
        )
        self.assertIn("component", scenario.fault_phases)

        replacement_request = _SyntheticRequest(ranges[1]["id"])
        scenario.prepare_request(replacement_request)
        self.assertFalse(
            scenario.is_retired_request(replacement_request),
            "Replacement requests must bypass the retired alias fault",
        )
        self.assertIn(scenario.parent_id, scenario.retired)


class TestSearchSplitScenarioStateTransitionAsync(unittest.IsolatedAsyncioTestCase):
    async def test_component_failure_occurs_after_successful_page_async(self):
        ranges = [
            {"id": "900001", "minInclusive": "00", "maxExclusive": "20"},
            {"id": "900002", "minInclusive": "20", "maxExclusive": "40"},
            {"id": "900003", "minInclusive": "40", "maxExclusive": "60"},
            {"id": "900004", "minInclusive": "60", "maxExclusive": "80"},
        ]
        scenario = _SearchSplitScenario(ranges, phase="component", start=1)
        scenario.statistics_ranges = {target["id"] for target in ranges}

        first_request = _SyntheticRequest(scenario.parent_id)
        scenario.prepare_request(first_request)
        self.assertEqual(
            first_request.headers[HttpHeaders.PartitionKeyRangeID],
            ranges[1]["id"],
        )
        self.assertFalse(scenario.is_retired_request(first_request))

        first_page = _SyntheticSearchResponse(
            [{"payload": {"id": "search-result-1"}}],
            continuation="component-page-checkpoint",
        )
        scenario.observe_page(
            first_request,
            first_page,
            lambda request, status_code, content: first_page,
        )

        second_request = _SyntheticRequest(
            scenario.parent_id,
            continuation="component-page-checkpoint",
        )
        scenario.prepare_request(second_request)
        self.assertTrue(scenario.is_retired_request(second_request))

        error = scenario.gone(second_request)
        self.assertEqual(error.status_code, StatusCodes.GONE)
        self.assertEqual(error.sub_status, SubStatusCodes.PARTITION_KEY_RANGE_GONE)
        self.assertIn("component", scenario.fault_phases)

        replacement_request = _SyntheticRequest(ranges[1]["id"])
        scenario.prepare_request(replacement_request)
        self.assertFalse(scenario.is_retired_request(replacement_request))


class _SearchServiceFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.host = test_config.TestConfig.host
        cls.key = test_config.TestConfig.masterKey
        cls.management = CosmosClient(cls.host, cls.key)
        cls.addClassCleanup(cls.management.close)
        cls.database_id = test_config.unique_database_id("search-split-fi")
        cls.addClassCleanup(cls.cleanup_database)
        database = test_config.retry_control_plane(cls.management.create_database, cls.database_id)

        indexing_policy = test_config.get_vector_indexing_policy("flat")
        indexing_policy["fullTextIndexes"] = [{"path": "/text"}]
        cls.container = test_config.retry_control_plane(
            database.create_container,
            id="search-items",
            partition_key=PartitionKey(path="/pk"),
            offer_throughput=31000,
            indexing_policy=indexing_policy,
            vector_embedding_policy=test_config.get_vector_embedding_policy(
                data_type="float32", distance_function="euclidean", dimensions=2
            ),
            full_text_policy=test_config.get_full_text_policy(path="/text"),
        )
        cls.ranges = sorted(
            cls.container.client_connection._ReadPartitionKeyRanges(cls.container.container_link),
            key=lambda target: target["minInclusive"],
        )
        if len(cls.ranges) < 4:
            raise AssertionError("Search fault injection requires at least four physical ranges")

        partition_key = PartitionKey(path="/pk")
        cls.range_keys = []
        for range_index, target in enumerate(cls.ranges):
            for attempt in range(10000):
                key = "search-range-{}-{}".format(range_index, attempt)
                epk = partition_key._get_effective_partition_key_string([key])
                if target["minInclusive"] <= epk < target["maxExclusive"]:
                    cls.range_keys.append(key)
                    break
            else:
                raise AssertionError("Could not generate a partition key in each required range")

        cls.range_by_id = {}
        cls.expected = []
        document_count = 24 * len(cls.ranges)
        for ordinal in range(document_count):
            range_index = ordinal % len(cls.ranges)
            item = {
                "id": "search-item-{:04d}".format(ordinal),
                "pk": cls.range_keys[range_index],
                "ordinal": ordinal,
                "embedding": [float(ordinal + 1), 0.0],
                "text": "needle " * (ordinal + 1),
            }
            test_config.retry_control_plane(cls.container.create_item, item)
            cls.expected.append(item)
            cls.range_by_id[item["id"]] = cls.ranges[range_index]["id"]

    @classmethod
    def cleanup_database(cls):
        try:
            test_config.retry_control_plane(cls.management.delete_database, cls.database_id)
        except exceptions.CosmosResourceNotFoundError:
            pass

    def _vector_query(self, top=None, offset=None, limit=None):
        select = "SELECT "
        if top is not None:
            select += "TOP {} ".format(top)
        query = (
            select
            + "c.id AS id, c.ordinal AS ordinal, "
            "VectorDistance(c.embedding, [0, 0]) AS distance FROM c "
            "ORDER BY VectorDistance(c.embedding, [0, 0])"
        )
        if offset is not None:
            query += " OFFSET {} LIMIT {}".format(offset, limit)
        return query

    def _hybrid_query(self, top=None, offset=None, limit=None):
        select = "SELECT "
        if top is not None:
            select += "TOP {} ".format(top)
        parameters = [
            {"name": "@pk{}".format(index), "value": key} for index, key in enumerate(self.range_keys)
        ]
        partition_parameters = ", ".join(parameter["name"] for parameter in parameters)
        query = (
            select
            + "c.id AS id, c.ordinal AS ordinal FROM c "
            "WHERE c.pk IN ({}) ".format(partition_parameters)
            + "ORDER BY RANK RRF(FullTextScore(c.text, 'needle'), "
            "VectorDistance(c.embedding, [0, 0]), [1, 2])"
        )
        if offset is not None:
            query += " OFFSET {} LIMIT {}".format(offset, limit)
        return query, parameters

    @staticmethod
    def _result_ids(rows):
        return [row["id"] for row in rows]

    def _run_search_sync(self, query, scenario=None, parameters=None):
        client_options = {"transport": _SplitTransport(scenario)} if scenario else {}
        with test_config.TestConfig.create_data_client(**client_options) as client:
            client.client_connection._routing_map_provider.clear_cache()
            container = client.get_database_client(self.database_id).get_container_client("search-items")
            pages = container.query_items(
                query,
                parameters=parameters,
                enable_cross_partition_query=True,
                max_item_count=7,
            ).by_page()
            pages._ex_context._create_execution_context_with_query_plan()
            pipeline = pages._ex_context._execution_context
            aggregator = pipeline._execution_context
            rows = [row for page in pages for row in page]
            return rows, aggregator

    async def _run_search_async(self, query, scenario=None, parameters=None):
        client_options = {"transport": _AsyncSplitTransport(scenario)} if scenario else {}
        async with test_config.TestConfig.create_data_client_async(**client_options) as client:
            client.client_connection._routing_map_provider.clear_cache()
            container = client.get_database_client(self.database_id).get_container_client("search-items")
            pages = container.query_items(
                query,
                parameters=parameters,
                enable_cross_partition_query=True,
                max_item_count=7,
            ).by_page()
            await pages._ex_context._create_execution_context_with_query_plan()
            pipeline = pages._ex_context._execution_context
            aggregator = pipeline._execution_context
            rows = []
            async for page in pages:
                rows.extend([row async for row in page])
            return rows, aggregator

    def assert_search_rows(self, actual, expected):
        actual_ids = self._result_ids(actual)
        self.assertEqual(actual, expected)
        self.assertEqual(len(actual_ids), len(set(actual_ids)), "Search recovery must not duplicate candidates")

    def assert_replacement_branches_contributed(self, rows, scenario):
        result_ids = set(self._result_ids(rows))
        for target in self.ranges[scenario.start : scenario.start + scenario.width]:
            self.assertTrue(
                any(self.range_by_id[result_id] == target["id"] for result_id in result_ids),
                "Every replacement branch must contribute a final search result",
            )


@pytest.mark.cosmosAADQuery
@pytest.mark.cosmosSearchQuery
class TestSearchSplitFaultInjection(_SearchServiceFixture):
    def test_vector_search_recovers_before_first_page(self):
        reference_query = self._vector_query(top=40)
        reference, _ = self._run_search_sync(reference_query)
        self.assertEqual(self._result_ids(reference), [row["id"] for row in self.expected[:40]])
        cases = (
            (_SplitScenario(self.ranges), reference_query, reference),
            (_SplitScenario(self.ranges, cascading=True), self._vector_query(offset=5, limit=30), reference[5:35]),
        )
        for scenario, query, expected in cases:
            with self.subTest(cascading=scenario.cascading):
                rows, _ = self._run_search_sync(query, scenario)
                self.assert_search_rows(rows, expected)
                self.assertEqual(scenario.successful_pages[scenario.parent_id], 0)
                scenario.assert_recovery(self)
                self.assert_replacement_branches_contributed(rows, scenario)

    def test_vector_search_propagates_unrelated_errors_and_bounds_recovery(self):
        query = self._vector_query(top=40)
        for case in (
            {"exhaust": True},
            {"status": StatusCodes.BAD_REQUEST, "sub_status": 0},
        ):
            with self.subTest(**case):
                scenario = _SplitScenario(self.ranges, **case)
                with self.assertRaises(exceptions.CosmosHttpResponseError) as raised:
                    self._run_search_sync(query, scenario)
                scenario.assert_failure(self, raised.exception)


@pytest.mark.cosmosAADQuery
@pytest.mark.cosmosSearchQuery
class TestSearchSplitFaultInjectionAsync(_SearchServiceFixture, unittest.IsolatedAsyncioTestCase):
    async def test_vector_search_recovers_before_first_page_async(self):
        reference_query = self._vector_query(top=40)
        reference, _ = await self._run_search_async(reference_query)
        self.assertEqual(self._result_ids(reference), [row["id"] for row in self.expected[:40]])
        cases = (
            (_SplitScenario(self.ranges), reference_query, reference),
            (_SplitScenario(self.ranges, cascading=True), self._vector_query(offset=5, limit=30), reference[5:35]),
        )
        for scenario, query, expected in cases:
            with self.subTest(cascading=scenario.cascading):
                rows, _ = await self._run_search_async(query, scenario)
                self.assert_search_rows(rows, expected)
                self.assertEqual(scenario.successful_pages[scenario.parent_id], 0)
                scenario.assert_recovery(self)
                self.assert_replacement_branches_contributed(rows, scenario)

    async def test_vector_search_propagates_unrelated_errors_and_bounds_recovery_async(self):
        query = self._vector_query(top=40)
        for case in (
            {"exhaust": True},
            {"status": StatusCodes.BAD_REQUEST, "sub_status": 0},
        ):
            with self.subTest(**case):
                scenario = _SplitScenario(self.ranges, **case)
                with self.assertRaises(exceptions.CosmosHttpResponseError) as raised:
                    await self._run_search_async(query, scenario)
                scenario.assert_failure(self, raised.exception)


    def test_hybrid_search_recovers_with_exact_baseline_statistics_and_window(self):
        full_query, parameters = self._hybrid_query(top=40)
        full_results, full_aggregator = self._run_search_sync(full_query, parameters=parameters)
        window_query, window_parameters = self._hybrid_query(offset=5, limit=30)
        baseline_window, baseline_window_aggregator = self._run_search_sync(
            window_query, parameters=window_parameters
        )
        self.assertEqual(baseline_window, full_results[5:35])
        baseline_statistics = full_aggregator._aggregated_global_statistics
        self.assertEqual(baseline_window_aggregator._aggregated_global_statistics, baseline_statistics)

        scenarios = (
            _SearchSplitScenario(self.ranges, phase="statistics"),
            _SearchSplitScenario(self.ranges, phase="component", start=1),
            _SearchSplitScenario(self.ranges, phase="statistics", cascading=True),
        )
        for scenario in scenarios:
            with self.subTest(phase=scenario.phase, cascading=scenario.cascading):
                rows, aggregator = self._run_search_sync(window_query, scenario, window_parameters)
                self.assert_search_rows(rows, baseline_window)
                self.assertEqual(aggregator._aggregated_global_statistics, baseline_statistics)
                scenario.assert_search_recovery(self)
                self.assert_replacement_branches_contributed(rows, scenario)
                if scenario.phase == "component":
                    scenario.assert_component_scope(self)
                    component_ranges = {
                        range_id
                        for range_id, phase, _, _ in scenario.scoped_requests
                        if phase == "component"
                    }
                    self.assertEqual(component_ranges, {target["id"] for target in self.ranges})

    def test_hybrid_search_propagates_unrelated_errors_and_bounds_recovery(self):
        query, parameters = self._hybrid_query(top=40)
        for case in (
            {"exhaust": True},
            {"status": StatusCodes.BAD_REQUEST, "sub_status": 0},
        ):
            with self.subTest(**case):
                scenario = _SearchSplitScenario(self.ranges, phase="statistics", **case)
                with self.assertRaises(exceptions.CosmosHttpResponseError) as raised:
                    self._run_search_sync(query, scenario, parameters)
                scenario.assert_failure(self, raised.exception)


    async def test_hybrid_search_recovers_with_exact_baseline_statistics_and_window_async(self):
        full_query, parameters = self._hybrid_query(top=40)
        full_results, full_aggregator = await self._run_search_async(full_query, parameters=parameters)
        window_query, window_parameters = self._hybrid_query(offset=5, limit=30)
        baseline_window, baseline_window_aggregator = await self._run_search_async(
            window_query, parameters=window_parameters
        )
        self.assertEqual(baseline_window, full_results[5:35])
        baseline_statistics = full_aggregator._aggregated_global_statistics
        self.assertEqual(baseline_window_aggregator._aggregated_global_statistics, baseline_statistics)

        scenarios = (
            _SearchSplitScenario(self.ranges, phase="statistics"),
            _SearchSplitScenario(self.ranges, phase="component", start=1),
            _SearchSplitScenario(self.ranges, phase="statistics", cascading=True),
        )
        for scenario in scenarios:
            with self.subTest(phase=scenario.phase, cascading=scenario.cascading):
                rows, aggregator = await self._run_search_async(window_query, scenario, window_parameters)
                self.assert_search_rows(rows, baseline_window)
                self.assertEqual(aggregator._aggregated_global_statistics, baseline_statistics)
                scenario.assert_search_recovery(self)
                self.assert_replacement_branches_contributed(rows, scenario)
                if scenario.phase == "component":
                    scenario.assert_component_scope(self)
                    component_ranges = {
                        range_id
                        for range_id, phase, _, _ in scenario.scoped_requests
                        if phase == "component"
                    }
                    self.assertEqual(component_ranges, {target["id"] for target in self.ranges})

    async def test_hybrid_search_propagates_unrelated_errors_and_bounds_recovery_async(self):
        query, parameters = self._hybrid_query(top=40)
        for case in (
            {"exhaust": True},
            {"status": StatusCodes.BAD_REQUEST, "sub_status": 0},
        ):
            with self.subTest(**case):
                scenario = _SearchSplitScenario(self.ranges, phase="statistics", **case)
                with self.assertRaises(exceptions.CosmosHttpResponseError) as raised:
                    await self._run_search_async(query, scenario, parameters)
                scenario.assert_failure(self, raised.exception)


@pytest.mark.cosmosEmulator
class TestQuerySplitFaultInjection(_ServiceFixture):
    def test_query_page_timeout(self):
        for merge in (False, True):
            for scope in (TimeoutScope.PAGE, TimeoutScope.OPERATION):
                with self.subTest(merge=merge, scope=scope):
                    scenario = _MergeScenario(self.ranges, self.merge_boundaries[0], after_page=True) if merge else None
                    page_size = 2 if merge else 7
                    transport = _SplitTransport(scenario) if scenario else FaultInjectionTransport()
                    with CosmosClient(self.host, self.key, transport=transport) as client:
                        client.client_connection._routing_map_provider.clear_cache()
                        container = client.get_database_client(self.database_id).get_container_client("items")
                        pages = container.query_items(
                            "SELECT c.id, c.ordinal FROM c ORDER BY c.ordinal",
                            enable_cross_partition_query=True,
                            max_item_count=page_size,
                            timeout=10,
                            request_options={_Constants.TimeoutScope: scope},
                        ).by_page()
                        pages._ex_context._create_execution_context_with_query_plan()
                        rows = list(next(pages))
                        self.assertEqual(rows, self.expected[:page_size])
                        if scenario:
                            while len(scenario.checkpoints) < 2:
                                rows.extend(next(pages))
                            self.assertLess(len(rows), len(self.expected))
                        # Caller processing time must not consume the next page's budget.
                        time.sleep(10.1)
                        if scope == TimeoutScope.OPERATION:
                            with self.assertRaises(exceptions.CosmosClientTimeoutError):
                                next(pages)
                        else:
                            rows.extend(row for page in pages for row in page)
                            self.assertEqual(rows, self.expected)
                            if scenario:
                                scenario.assert_recovery(self)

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
    async def test_query_page_timeout_async(self):
        for merge in (False, True):
            for scope in (TimeoutScope.PAGE, TimeoutScope.OPERATION):
                with self.subTest(merge=merge, scope=scope):
                    scenario = _MergeScenario(self.ranges, self.merge_boundaries[0], after_page=True) if merge else None
                    page_size = 2 if merge else 7
                    transport = _AsyncSplitTransport(scenario) if scenario else FaultInjectionTransportAsync()
                    async with AsyncCosmosClient(self.host, self.key, transport=transport) as client:
                        client.client_connection._routing_map_provider.clear_cache()
                        container = client.get_database_client(self.database_id).get_container_client("items")
                        pages = container.query_items(
                            "SELECT c.id, c.ordinal FROM c ORDER BY c.ordinal",
                            max_item_count=page_size,
                            timeout=10,
                            request_options={_Constants.TimeoutScope: scope},
                        ).by_page()
                        await pages._ex_context._create_execution_context_with_query_plan()
                        rows = [row async for row in await pages.__anext__()]
                        self.assertEqual(rows, self.expected[:page_size])
                        if scenario:
                            while len(scenario.checkpoints) < 2:
                                rows.extend([row async for row in await pages.__anext__()])
                            self.assertLess(len(rows), len(self.expected))
                        await asyncio.sleep(10.1)
                        if scope == TimeoutScope.OPERATION:
                            with self.assertRaises(exceptions.CosmosClientTimeoutError):
                                await pages.__anext__()
                        else:
                            async for page in pages:
                                rows.extend([row async for row in page])
                            self.assertEqual(rows, self.expected)
                            if scenario:
                                scenario.assert_recovery(self)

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
