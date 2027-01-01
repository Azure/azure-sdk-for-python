# The MIT License (MIT)
# Copyright (c) 2024 Microsoft Corporation

"""Internal class for multi execution context aggregator implementation in the Azure Cosmos database service.
"""
from collections import deque

from azure.cosmos._execution_context.aio.base_execution_context import _QueryExecutionContextBase
from azure.cosmos._execution_context.aio.multi_execution_aggregator import _MultiExecutionContextAggregator
from azure.cosmos._execution_context.aio import document_producer
from azure.cosmos._routing import routing_range
from azure.cosmos import exceptions
from azure.cosmos._routing._routing_map_provider_common import (
    _deterministic_backoff_for_attempt,
    _jittered_backoff,
)

# pylint: disable=protected-access

class _NonStreamingOrderByContextAggregator(_QueryExecutionContextBase):
    """This class is a subclass of the query execution context base and serves for
    non-streaming order by queries. It is very similar to the existing MultiExecutionContextAggregator,
    but is needed since we're dealing with items and not document producers.

    This class builds upon the multi-execution aggregator, building a document producer per partition
    and draining their results entirely in order to create the result set relevant to the filters passed
    by the user.
    """

    def __init__(self, client, resource_link, query, options, partitioned_query_ex_info,
                 response_hook, raw_response_hook):
        super(_NonStreamingOrderByContextAggregator, self).__init__(client, options)

        # use the routing provider in the client
        self._routing_provider = client._routing_map_provider
        self._client = client
        self._resource_link = resource_link
        self._query = query
        self._partitioned_query_ex_info = partitioned_query_ex_info
        self._orderByPQ = _MultiExecutionContextAggregator.PriorityQueue()
        self._document_producer_comparator = (
            document_producer._NonStreamingOrderByComparator(partitioned_query_ex_info.get_order_by()))
        self._response_hook = response_hook
        self._raw_response_hook = raw_response_hook


    async def __anext__(self):
        """Returns the next result

        :return: The next result.
        :rtype: dict
        :raises StopIteration: If no more result is left.
        """
        if self._orderByPQ.size() > 0:
            res = await self._orderByPQ.pop_async(self._document_producer_comparator)
            return res
        raise StopAsyncIteration

    async def fetch_next_block(self):

        raise NotImplementedError("You should use pipeline's fetch_next_block.")

    def _createTargetPartitionQueryExecutionContext(
        self, partition_key_target_range, continuation=None, query_range=None
    ):
        rewritten_query = self._partitioned_query_ex_info.get_rewritten_query()
        if rewritten_query:
            if isinstance(self._query, dict):
                # this is a parameterized query, collect all the parameters
                query = dict(self._query)
                query["query"] = rewritten_query
            else:
                query = rewritten_query
        else:
            query = self._query

        return document_producer._DocumentProducer(
            partition_key_target_range,
            self._client,
            self._resource_link,
            query,
            self._document_producer_comparator,
            self._options,
            self._response_hook,
            self._raw_response_hook,
            query_range=query_range,
            continuation=continuation,
        )

    async def _get_target_partition_key_range(self):
        query_ranges = self._get_normalized_query_ranges()
        if not query_ranges:
            return []
        return await self._routing_provider.get_overlapping_ranges(
            self._resource_link,
            query_ranges,
            self._options
        )

    def _get_normalized_query_ranges(self):
        query_ranges = []
        for range_as_dict in self._partitioned_query_ex_info.get_query_ranges():
            query_range = routing_range.Range.ParseFromDict(range_as_dict)
            if not query_range.isEmpty():
                query_ranges.append(query_range.to_normalized_range())
        return query_ranges

    async def _get_scoped_target_partition_key_ranges(self):
        query_ranges = self._get_normalized_query_ranges()
        if not query_ranges:
            return []
        scoped_ranges = []
        for target_range in await self._get_target_partition_key_range():
            physical_range = routing_range.Range.PartitionKeyRangeToRange(target_range)
            for query_range in query_ranges:
                lower = max(physical_range.min, query_range.min)
                upper = min(physical_range.max, query_range.max)
                if lower < upper:
                    scoped_ranges.append(
                        (
                            target_range,
                            {"minInclusive": lower, "maxExclusive": upper},
                        )
                    )
        return scoped_ranges

    async def _configure_partition_ranges(self):
        producers = [
            (
                self._createTargetPartitionQueryExecutionContext(
                    target_range, query_range=query_range
                ),
                query_range,
            )
            for target_range, query_range in await self._get_scoped_target_partition_key_ranges()
        ]
        pq_size = self._partitioned_query_ex_info.get_top() or (
            self._partitioned_query_ex_info.get_limit() + self._partitioned_query_ex_info.get_offset()
        )
        await self._collect_producer_results(
            producers, pq_size, self._partitioned_query_ex_info.get_order_by()
        )

    async def _collect_producer_results(self, producers, pq_size, sort_orders):
        pending = deque((producer, scope, 0, 0) for producer, scope in producers)
        while pending:
            producer, scope, split_retry_count, stale_count = pending.popleft()
            try:
                while True:
                    result = await producer.peek()
                    item_result = document_producer._NonStreamingItemResultProducer(result, sort_orders)
                    await self._orderByPQ.push_async(item_result, self._document_producer_comparator)
                    await producer.__anext__()
            except StopAsyncIteration:
                if len(self._orderByPQ._heap) > pq_size:
                    self._orderByPQ._heap = [
                        await self._orderByPQ.pop_async(self._document_producer_comparator)
                        for _ in range(pq_size)
                    ]
            except exceptions.CosmosHttpResponseError as error:
                if not exceptions._partition_range_is_gone(error):
                    raise

                replacement_ranges = await self._get_replacement_ranges(scope)
                if not replacement_ranges:
                    raise

                unchanged = (
                    len(replacement_ranges) == 1
                    and replacement_ranges[0][0]["id"] == producer.get_target_range()["id"]
                    and replacement_ranges[0][1] == scope
                )
                if unchanged:
                    if stale_count >= _MultiExecutionContextAggregator._MAX_STALE_ROUTING_RETRIES:
                        raise
                    stale_count += 1
                    await self._client.pipeline_client._pipeline._transport.sleep(
                        _jittered_backoff(_deterministic_backoff_for_attempt(stale_count))
                    )
                else:
                    if split_retry_count >= _MultiExecutionContextAggregator._MAX_REBUILD_SPLIT_RETRIES:
                        raise
                    split_retry_count += 1
                    stale_count = 0

                continuation = producer.get_continuation()
                replacements = [
                    (
                        self._createTargetPartitionQueryExecutionContext(
                            target_range,
                            continuation=continuation,
                            query_range=replacement_scope,
                        ),
                        replacement_scope,
                    )
                    for target_range, replacement_scope in replacement_ranges
                ]
                pending.extendleft(
                    (replacement, replacement_scope, split_retry_count, stale_count)
                    for replacement, replacement_scope in reversed(replacements)
                )

    async def _get_replacement_ranges(self, scope):
        self._routing_provider = self._client._routing_map_provider
        failed_range = routing_range.Range(
            scope["minInclusive"], scope["maxExclusive"], True, False
        )
        repaired_ranges = await self._routing_provider.get_overlapping_ranges(
            self._resource_link, [failed_range], self._options
        )
        replacements = []

        for target_range in repaired_ranges:
            physical_range = routing_range.Range.PartitionKeyRangeToRange(target_range)
            lower = max(failed_range.min, physical_range.min)
            upper = min(failed_range.max, physical_range.max)
            if lower < upper:
                replacement_scope = {"minInclusive": lower, "maxExclusive": upper}
                replacements.append((target_range, replacement_scope))

        return replacements
