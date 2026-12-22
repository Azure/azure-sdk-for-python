# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

from unittest.mock import AsyncMock, Mock

import pytest

from azure.cosmos import PartitionKey, _base, documents
from azure.cosmos._cosmos_client_connection import CosmosClientConnection
from azure.cosmos.aio._cosmos_client_connection_async import CosmosClientConnection as AsyncConnection
from azure.cosmos._execution_context.multi_execution_aggregator import _MultiExecutionContextAggregator
from azure.cosmos._execution_context.aio.multi_execution_aggregator import (
    _MultiExecutionContextAggregator as AsyncAggregator,
)
from azure.cosmos.http_constants import HttpHeaders, ResourceType
from azure.cosmos.partition_key import NonePartitionKeyValue, _Undefined


def _query_client(monkeypatch, async_client):
    connection = AsyncConnection if async_client else CosmosClientConnection
    client = connection.__new__(connection)
    client.default_headers = {}
    client.UseMultipleWriteLocations = False
    client.master_key = client.resource_tokens = client.client_id = None
    client.connection_policy = documents.ConnectionPolicy()
    client.availability_strategy = client.availability_strategy_executor = None
    client.availability_strategy_max_concurrency = None
    client._query_compatibility_mode = client._QueryCompatibilityMode.Default
    client._UpdateSessionIfRequired = Mock()
    client._routing_map_provider = Mock()
    mock = AsyncMock if async_client else Mock
    monkeypatch.setattr(_base, "set_session_token_header_async" if async_client else "set_session_token_header", mock())
    return client, mock


@pytest.mark.asyncio
@pytest.mark.parametrize("async_client", [False, True])
async def test_order_by_filters_only_narrowed_replacements(monkeypatch, async_client):
    client, mock = _query_client(monkeypatch, async_client)
    plan = Mock()
    plan.get_order_by.return_value = ["Ascending"]
    plan.get_rewritten_query.return_value = None
    aggregator = (AsyncAggregator if async_client else _MultiExecutionContextAggregator)(
        client, "dbs/db/colls/c1", "SELECT * FROM c ORDER BY c.id", {}, plan, None, None
    )
    client._CosmosClientConnection__Post = mock(
        return_value=({"Documents": [{"id": "item"}]}, {HttpHeaders.Continuation: "checkpoint"})
    )

    async def fetch(producer):
        context = producer._ex_context
        result = context._fetch_items_helper_no_retries(context._fetch_function)
        if async_client:
            await result
        return client._CosmosClientConnection__Post.call_args.args[3]

    async def replacements(producer, targets):
        client._routing_map_provider.get_overlapping_ranges = mock(return_value=targets)
        result = aggregator._get_replacement_producers(producer)
        return await result if async_client else result

    epk_headers = {HttpHeaders.StartEpkString, HttpHeaders.EndEpkString, HttpHeaders.ReadFeedKeyType}
    producers = [
        aggregator._createTargetPartitionQueryExecutionContext({"id": "0", "minInclusive": "", "maxExclusive": "55"}),
        aggregator._createTargetPartitionQueryExecutionContext({"id": "1", "minInclusive": "55", "maxExclusive": "FF"}),
    ]
    for rid, producer in enumerate(producers):
        headers = await fetch(producer)
        assert headers[HttpHeaders.PartitionKeyRangeID] == str(rid)
        assert epk_headers.isdisjoint(headers)

    # The second producer's checkpoint must not expand to the entire merged partition.
    (merged,) = await replacements(producers[1], [{"id": "2", "minInclusive": "", "maxExclusive": "FF"}])
    headers = await fetch(merged)
    assert headers[HttpHeaders.PartitionKeyRangeID] == "2"
    assert headers[HttpHeaders.Continuation] == "checkpoint"
    assert headers[HttpHeaders.StartEpkString] == "55"
    assert headers[HttpHeaders.EndEpkString] == "FF"
    assert headers[HttpHeaders.ReadFeedKeyType] == "EffectivePartitionKeyRange"

    # Splitting again must use the clipped checkpoint, not the merged physical range.
    left, right = await replacements(merged, [
        {"id": "3", "minInclusive": "", "maxExclusive": "77"},
        {"id": "4", "minInclusive": "77", "maxExclusive": "FF00"},
    ])
    headers = await fetch(left)
    assert headers[HttpHeaders.Continuation] == "checkpoint"
    assert headers[HttpHeaders.StartEpkString] == "55"
    assert headers[HttpHeaders.EndEpkString] == "77"
    headers = await fetch(right)
    assert headers[HttpHeaders.Continuation] == "checkpoint"
    assert epk_headers.isdisjoint(headers)


@pytest.mark.asyncio
@pytest.mark.parametrize("async_client", [False, True])
async def test_partial_key_survives_split_and_resume(monkeypatch, async_client):
    client, mock = _query_client(monkeypatch, async_client)

    key = PartitionKey(path=["/tenant", "/user", "/session"], kind="MultiHash")
    prefix = ('a"b', 0)
    scope = key._get_epk_range_for_prefix_partition_key(prefix)
    split = scope.min + "20"
    children = [
        {"id": "1", "minInclusive": "", "maxExclusive": split},
        {"id": "2", "minInclusive": split, "maxExclusive": "FF"},
    ]
    parent = [{"id": "0", "minInclusive": "", "maxExclusive": "FF"}]

    def overlaps(_rid, ranges, _options):
        # The first lookup seeds the queue. The parent splits before the first POST.
        if client._routing_map_provider.get_overlapping_ranges.call_count == 1:
            return parent
        return [r for r in children if r["minInclusive"] < ranges[0].max and ranges[0].min < r["maxExclusive"]]

    client._routing_map_provider.get_overlapping_ranges = mock(side_effect=overlaps)
    requests = []

    def post(_path, _params, _query, headers, **kwargs):
        requests.append(dict(headers))
        return {"Documents": [{"id": headers[HttpHeaders.PartitionKeyRangeID]}]}, {}

    client._CosmosClientConnection__Post = mock(side_effect=post)

    async def page(options):
        args = ("/dbs/db/colls/c1/docs", "rid-c1", "SELECT * FROM c", options)
        if async_client:
            options["partitionKey"] = prefix
            return await client.QueryFeed(*args, containerProperties=AsyncMock(return_value={"partitionKey": key}))
        return client.QueryFeed(*args, prefix_partition_key_object=key, prefix_partition_key_value=prefix)

    first, headers = await page({})
    second, headers = await page({"continuation": headers[HttpHeaders.Continuation]})
    assert first + second == [{"id": "1"}, {"id": "2"}]
    assert HttpHeaders.Continuation not in headers
    assert len(requests) == 2
    for request in requests:
        assert request[HttpHeaders.PartialPartitionKey] == '["a\\"b",0]'
        assert HttpHeaders.PartitionKey not in request
        assert request[HttpHeaders.ReadFeedKeyType] == "EffectivePartitionKeyRange"
        assert request[HttpHeaders.StartEpkString] == scope.min
        assert request[HttpHeaders.EndEpkString] == scope.max


@pytest.mark.parametrize("prefix,plan", [([], False), ([NonePartitionKeyValue], False), (["tenant"], True)])
def test_no_partial_header_for_empty_or_missing_keys_or_query_plans(prefix, plan):
    headers = {}
    _base._set_hpk_prefix_headers(headers, prefix, ResourceType.Document, plan)
    assert HttpHeaders.PartialPartitionKey not in headers


@pytest.mark.parametrize("key", [["tenant", "user"], _Undefined()])
def test_point_reads_only_send_partition_key(key):
    client = Mock(master_key=None, resource_tokens=None, client_id=None, UseMultipleWriteLocations=False)
    headers = _base.GetHeaders(client, {}, "get", "docs/1", "1", ResourceType.Document,
                               documents._OperationType.Read, {"partitionKey": key})
    assert HttpHeaders.PartitionKey in headers
    assert HttpHeaders.PartialPartitionKey not in headers
