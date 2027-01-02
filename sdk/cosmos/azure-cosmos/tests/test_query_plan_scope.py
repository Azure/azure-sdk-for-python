# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

from unittest.mock import AsyncMock, Mock

import pytest

from azure.cosmos import PartitionKey, _retry_utility, documents, exceptions
from azure.cosmos._cosmos_client_connection import CosmosClientConnection
from azure.cosmos._routing.routing_range import Range
from azure.cosmos.aio import _retry_utility_async
from azure.cosmos.aio._cosmos_client_connection_async import CosmosClientConnection as AsyncConnection
from azure.cosmos.http_constants import HttpHeaders, SubStatusCodes


@pytest.fixture(params=[False, True], ids=["sync", "async"])
def run_query(request, monkeypatch):
    is_async = request.param
    connection = AsyncConnection if is_async else CosmosClientConnection
    mock = AsyncMock if is_async else Mock
    client = connection.__new__(connection)
    client.connection_policy = documents.ConnectionPolicy()
    client._global_endpoint_manager = Mock()
    client.default_headers = {}
    client.UseMultipleWriteLocations = False
    client.master_key = client.resource_tokens = client.client_id = client.session = None
    client.availability_strategy = client.availability_strategy_executor = None
    client.availability_strategy_max_concurrency = None
    client._query_compatibility_mode = client._QueryCompatibilityMode.Default
    client._UpdateSessionIfRequired = Mock()
    client._routing_map_provider = Mock()
    client.refresh_routing_map_provider = mock()
    link = "dbs/db/colls/c"
    key = PartitionKey(path=["/tenant", "/user"], kind="MultiHash")
    properties = {"_rid": "rid", "partitionKey": key}
    client._CosmosClientConnection__container_properties_cache = {link: properties}
    if is_async:
        monkeypatch.setattr(_retry_utility_async, "ExecuteAsync", lambda c, m, fn, **kw: fn())
    else:
        monkeypatch.setattr(_retry_utility, "Execute", lambda c, m, fn, **kw: fn())

    async def run(scope, ranges, *, kind="streaming", split=False):
        partitions = [{"id": "0", "minInclusive": "", "maxExclusive": "40"},
                      {"id": "1", "minInclusive": "40", "maxExclusive": "FF"}]
        requests = []

        def overlaps(_, logical, options):
            return [p for p in partitions
                    if any(Range.overlaps(Range.PartitionKeyRangeToRange(p), r) for r in logical)]

        def post(path, params, query, headers, **kwargs):
            requests.append(dict(headers))
            if len(requests) == 1:
                error = exceptions.CosmosHttpResponseError(status_code=400, message="query plan required")
                error.sub_status = SubStatusCodes.CROSS_PARTITION_QUERY_NOT_SERVABLE
                raise error
            if split and len(requests) == 2:
                partitions[:1] = [{"id": "2", "minInclusive": "", "maxExclusive": "18"},
                                  {"id": "3", "minInclusive": "18", "maxExclusive": "40"}]
                error = exceptions.CosmosHttpResponseError(status_code=410, message="split")
                error.sub_status = SubStatusCodes.PARTITION_KEY_RANGE_GONE
                raise error
            return {"Documents": []}, {}

        plan = {"queryInfo": {}, "queryRanges": [r.to_dict() for r in ranges]}
        if kind == "vector":
            plan["queryInfo"] = {"hasNonStreamingOrderBy": True, "orderBy": ["Ascending"], "top": 1}
        elif kind == "hybrid":
            plan["hybridSearchQueryInfo"] = {
                "requiresGlobalStatistics": False, "take": 1, "skip": 0,
                "componentQueryInfos": [{"orderBy": ["Ascending"], "rewrittenQuery": "SELECT * FROM c"}],
            }
        client._routing_map_provider.get_overlapping_ranges = mock(side_effect=overlaps)
        client._CosmosClientConnection__Post = mock(side_effect=post)
        client._GetQueryPlanThroughGateway = mock(return_value=plan)
        options = {}
        kwargs = {"containerProperties": AsyncMock(return_value=properties)} if is_async else {}
        if isinstance(scope, Range):
            kwargs["feed_range"] = {"Range": scope.to_dict()}
        elif scope is not None:
            if not is_async and len(scope) == 1:
                kwargs.update(prefix_partition_key_object=key, prefix_partition_key_value=scope)
            else:
                options["partitionKey"] = scope
        pages = client.QueryItems(link, "SELECT * FROM c", options, **kwargs).by_page()
        if is_async:
            assert [page async for page in pages] == []
        else:
            assert list(pages) == []
        client._GetQueryPlanThroughGateway.assert_called_once()
        return requests[1:]

    return run


def bounds(requests):
    return [(h[HttpHeaders.PartitionKeyRangeID], h[HttpHeaders.StartEpkString], h[HttpHeaders.EndEpkString])
            for h in requests]


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["streaming", "vector", "hybrid"])
async def test_plan_preserves_feed_range(run_query, kind):
    requests = await run_query(Range("10", "20", True, False), [Range.get_full_range()], kind=kind)
    assert bounds(requests) == [("0", "10", "20")]


@pytest.mark.asyncio
async def test_plan_preserves_prefix(run_query):
    key = PartitionKey(path=["/tenant", "/user"], kind="MultiHash")
    prefix = key._get_epk_range_for_prefix_partition_key(["t1"])
    requests = await run_query(["t1"], [Range.get_full_range()])
    assert bounds(requests) == [("0", prefix.min, prefix.max)]
    assert HttpHeaders.PartitionKey not in requests[0]


@pytest.mark.asyncio
async def test_plan_intersects_before_fan_out(run_query):
    scope = Range("10", "60", True, False)
    requests = await run_query(scope, [Range("15", "50", True, False)])
    assert bounds(requests) == [("0", "15", "40"), ("1", "40", "50")]
    assert await run_query(scope, [Range("60", "70", True, False)]) == []


@pytest.mark.asyncio
async def test_separate_plan_ranges_in_one_partition(run_query):
    requests = await run_query(
        Range("", "30", True, False),
        [Range("", "", True, True), Range("10", "15", False, False), Range("20", "20", True, True)],
    )
    assert bounds(requests) == [("0", "", "00"), ("0", "11", "15"), ("0", "20", "21")]


@pytest.mark.asyncio
async def test_full_key_and_unscoped_routing_unchanged(run_query):
    requests = await run_query(["t1", "u1"], [Range("10", "20", True, False)])
    assert [h[HttpHeaders.PartitionKey] for h in requests] == ['["t1","u1"]']
    requests = await run_query(None, [Range.get_full_range()])
    assert bounds(requests) == [("0", "", "40"), ("1", "40", "FF")]


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["streaming", "vector", "hybrid"])
async def test_split_keeps_logical_bounds(run_query, kind):
    requests = await run_query(Range("10", "50", True, False), [Range.get_full_range()], kind=kind, split=True)
    assert bounds(requests) == [("0", "10", "40"), ("2", "10", "18"), ("3", "18", "40"), ("1", "40", "50")]
