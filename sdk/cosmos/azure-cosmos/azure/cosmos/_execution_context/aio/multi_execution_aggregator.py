# The MIT License (MIT)
# Copyright (c) 2021 Microsoft Corporation

# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:

# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.

# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

"""Internal class for multi execution context aggregator implementation in the Azure Cosmos database service.
"""
from collections import deque

from azure.cosmos._execution_context.aio.base_execution_context import _QueryExecutionContextBase
from azure.cosmos._execution_context.aio import document_producer, _queue_async_helper
from azure.cosmos._routing import routing_range
from azure.cosmos._routing._routing_map_provider_common import _deterministic_backoff_for_attempt, _jittered_backoff
from azure.cosmos import exceptions

# pylint: disable=protected-access


class _MultiExecutionContextAggregator(_QueryExecutionContextBase):
    """This class is capable of queries which requires rewriting based on
    backend's returned query execution info.

    This class maintains the execution context for each partition key range
    and aggregates the corresponding results from each execution context.

    When handling an orderby query, _MultiExecutionContextAggregator
    instantiates one instance of DocumentProducer per target partition key range
    and aggregates the result of each.
    """

    # TODO improvement: this class needs to be parallelized

    class PriorityQueue:
        """Provides a Priority Queue abstraction data structure"""

        def __init__(self):
            self._heap = []

        async def pop_async(self, document_producer_comparator):
            return await _queue_async_helper.heap_pop(self._heap, document_producer_comparator)

        async def push_async(self, item, document_producer_comparator):
            await _queue_async_helper.heap_push(self._heap, item, document_producer_comparator)

        def peek(self):
            return self._heap[0]

        def size(self):
            return len(self._heap)

    _MAX_REBUILD_SPLIT_RETRIES = 3
    _MAX_STALE_ROUTING_RETRIES = 5

    def __init__(self, client, resource_link, query, options, partitioned_query_ex_info,
                 response_hook, raw_response_hook):
        super(_MultiExecutionContextAggregator, self).__init__(client, options)

        # use the routing provider in the client
        self._routing_provider = client._routing_map_provider
        self._client = client
        self._resource_link = resource_link
        self._query = query
        self._partitioned_query_ex_info = partitioned_query_ex_info
        self._sort_orders = partitioned_query_ex_info.get_order_by()
        self._response_hook = response_hook
        self._raw_response_hook = raw_response_hook

        if self._sort_orders:
            self._document_producer_comparator = document_producer._OrderByDocumentProducerComparator(self._sort_orders)
        else:
            self._document_producer_comparator = document_producer._PartitionKeyRangeDocumentProducerComparator()

        self._orderByPQ = _MultiExecutionContextAggregator.PriorityQueue()

    async def __anext__(self):
        """Returns the next result

        :return: The next result.
        :rtype: dict
        :raises StopIteration: If no more result is left.
        """
        if self._orderByPQ.size() > 0:
            targetRangeExContext = await self._orderByPQ.pop_async(self._document_producer_comparator)
            res = await targetRangeExContext.__anext__()

            try:
                # TODO: we can also use more_itertools.peekable to be more python friendly
                await targetRangeExContext.peek()
                await self._orderByPQ.push_async(targetRangeExContext, self._document_producer_comparator)
            except exceptions.CosmosHttpResponseError as e:
                # Handle partition split during peek(). The _configure_partition_ranges method
                # handles Gone errors during initial setup when calling peek() on document producers.
                # However, partition splits can also occur while iterating through results. When
                # peek() is called to check if there are more results in a partition range and that
                # range has been split, it raises a Gone (410) error. We repair the document
                # producers with refreshed partition ranges and retry the fetch.
                if exceptions._partition_range_is_gone(e):
                    await self._repair_document_producer(targetRangeExContext)
                    return res
                raise
            except StopAsyncIteration:
                pass

            return res
        raise StopAsyncIteration

    async def fetch_next_block(self):

        raise NotImplementedError("You should use pipeline's fetch_next_block.")

    async def _repair_document_producer(self, failed_query_ex_context=None, split_retry_count=0):
        """Repairs the document producer context by using the re-initialized routing map provider in the client,
        which loads in a refreshed partition key range cache to re-create the partition key ranges.
        After loading this new cache, the document producers get re-created with the new valid ranges.

        :param failed_query_ex_context: The producer context that hit a split during iteration.
            When None, rebuild all producer contexts.
        :type failed_query_ex_context: Optional[~azure.cosmos._execution_context.aio.document_producer.DocumentProducer]
        :param int split_retry_count: Number of split-repair retries already attempted.
        """
        existing_contexts = []
        if failed_query_ex_context is not None and hasattr(self._orderByPQ, "_heap"):
            existing_contexts = list(self._orderByPQ._heap)

        # Default to full rebuild when no failed context is provided.
        if failed_query_ex_context is None:
            self._routing_provider = self._client._routing_map_provider
            targetPartitionRanges = await self._get_target_partition_key_range()
            rebuilt_contexts = [
                self._createTargetPartitionQueryExecutionContext(partitionTargetRange)
                for partitionTargetRange in targetPartitionRanges
            ]
            await self._rebuild_priority_queue(rebuilt_contexts, split_retry_count)
            return

        rebuilt_failed_contexts = await self._get_replacement_producers(failed_query_ex_context)
        await self._rebuild_priority_queue(existing_contexts + rebuilt_failed_contexts, split_retry_count)

    async def _get_replacement_producers(self, failed_query_ex_context):
        self._routing_provider = self._client._routing_map_provider
        failed_target_range = failed_query_ex_context.get_target_range()
        failed_range = routing_range.Range(
            failed_target_range["minInclusive"],
            failed_target_range["maxExclusive"],
            True,
            False,
        )
        repaired_ranges = await self._routing_provider.get_overlapping_ranges(
            self._resource_link,
            [failed_range],
            self._options,
        )
        # A split is observed only when the producer's buffered page is exhausted.
        # Each child must resume from that page's backend continuation, not restart.
        # Intersect physical replacements with the logical checkpoint's scope:
        # a merge, or a later split at a different boundary, must not widen it.
        continuation = failed_query_ex_context.get_continuation()
        return [
            self._createTargetPartitionQueryExecutionContext(
                dict(
                    partitionTargetRange.items(),
                    minInclusive=max(failed_range.min, partitionTargetRange["minInclusive"]),
                    maxExclusive=min(failed_range.max, partitionTargetRange["maxExclusive"]),
                ),
                continuation=continuation,
            )
            for partitionTargetRange in repaired_ranges
        ]

    async def _rebuild_priority_queue(self, query_contexts, split_retry_count=0):
        self._orderByPQ = self.PriorityQueue()
        pending_contexts = deque((context, split_retry_count, 0) for context in query_contexts)
        while pending_contexts:
            targetQueryExContext, retry_count, stale_count = pending_contexts.popleft()
            try:
                # TODO: we can also use more_itertools.peekable to be more python friendly
                await targetQueryExContext.peek()
                await self._orderByPQ.push_async(targetQueryExContext, self._document_producer_comparator)

            except exceptions.CosmosHttpResponseError as e:
                if exceptions._partition_range_is_gone(e):
                    replacements = await self._get_replacement_producers(targetQueryExContext)
                    unchanged = (
                        len(replacements) == 1
                        and replacements[0].get_target_range()["id"] == targetQueryExContext.get_target_range()["id"]
                    )
                    if unchanged:
                        # Stale snapshots are not another topology generation.
                        if stale_count >= self._MAX_STALE_ROUTING_RETRIES:
                            raise
                        stale_count += 1
                        await self._client.pipeline_client._pipeline._transport.sleep(
                            _jittered_backoff(_deterministic_backoff_for_attempt(stale_count))
                        )
                    else:
                        if retry_count >= self._MAX_REBUILD_SPLIT_RETRIES:
                            raise
                        retry_count += 1
                        stale_count = 0
                    # Preserve queued producers and pending siblings when a replacement splits again.
                    pending_contexts.extendleft(
                        (context, retry_count, stale_count) for context in reversed(replacements)
                    )
                    continue
                raise
            except StopAsyncIteration:
                continue

    def _createTargetPartitionQueryExecutionContext(self, partition_key_target_range, continuation=None):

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

        options = dict(self._options, _query_range=partition_key_target_range)
        if continuation is not None:
            options = dict(options, continuation=continuation)
        return document_producer._DocumentProducer(
            partition_key_target_range,
            self._client,
            self._resource_link,
            query,
            self._document_producer_comparator,
            options,
            self._response_hook,
            self._raw_response_hook
        )

    async def _get_target_partition_key_range(self):
        query_ranges = self._partitioned_query_ex_info.get_query_ranges()
        return await self._routing_provider.get_overlapping_ranges(
            self._resource_link,
            [routing_range.Range.ParseFromDict(range_as_dict) for range_as_dict in query_ranges],
            self._options
        )

    async def _configure_partition_ranges(self):
        # will be a list of (partition_min, partition_max) tuples
        targetPartitionRanges = await self._get_target_partition_key_range()

        targetPartitionQueryExecutionContextList = []
        for partitionTargetRange in targetPartitionRanges:
            # create and add the child execution context for the target range
            targetPartitionQueryExecutionContextList.append(
                self._createTargetPartitionQueryExecutionContext(partitionTargetRange)
            )

        await self._rebuild_priority_queue(targetPartitionQueryExecutionContextList)
