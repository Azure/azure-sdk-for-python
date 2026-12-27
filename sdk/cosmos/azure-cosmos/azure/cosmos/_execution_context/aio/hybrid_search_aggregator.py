# The MIT License (MIT)
# Copyright (c) 2024 Microsoft Corporation

"""Internal class for multi execution context aggregator implementation in the Azure Cosmos database service.
"""
from collections import deque

from azure.cosmos._execution_context.aio.base_execution_context import _QueryExecutionContextBase
from azure.cosmos._execution_context.aio import document_producer
from azure.cosmos._execution_context.aio.multi_execution_aggregator import _MultiExecutionContextAggregator
from azure.cosmos._execution_context.hybrid_search_aggregator import _rewrite_query_infos, \
    _rank_results, _coalesce_duplicate_rids, _attach_parameters, \
    _FULL_TEXT_SCORE_SCOPE_KEY, _FULL_TEXT_SCORE_SCOPE_LOCAL, _FULL_TEXT_SCORE_SCOPE_DEFAULT
from azure.cosmos._routing import routing_range
from azure.cosmos._routing._routing_map_provider_common import (
    _deterministic_backoff_for_attempt,
    _jittered_backoff,
)
from azure.cosmos import exceptions
from ..._constants import _Constants as Constants

# pylint: disable=protected-access


class _Placeholders:
    total_document_count = "{documentdb-formattablehybridsearchquery-totaldocumentcount}"
    formattable_total_word_count = "{{documentdb-formattablehybridsearchquery-totalwordcount-{0}}}"
    formattable_hit_counts_array = "{{documentdb-formattablehybridsearchquery-hitcountsarray-{0}}}"
    formattable_order_by = "{documentdb-formattableorderbyquery-filter}"


async def _drain_and_coalesce_results(document_producers_to_drain):
    all_results = []
    producer_count = 0
    for dp in document_producers_to_drain:
        if await _drain_producer(dp, all_results):
            producer_count += 1
    if producer_count > 1:
        all_results = _coalesce_duplicate_rids(all_results)
    return all_results, producer_count <= 1


async def _drain_producer(dp, all_results):
    has_results = False
    while True:
        try:
            result = await dp.peek()
            all_results.append(result)
            has_results = True
            await dp.__anext__()
        except StopAsyncIteration:
            return has_results


class _HybridSearchContextAggregator(_QueryExecutionContextBase):  # pylint: disable=too-many-instance-attributes
    """This class is a subclass of the query execution context base and serves for
    full text search and hybrid search queries. It is very similar to the existing MultiExecutionContextAggregator,
    but is needed since we have a lot more additional client-side logic to take care of.

    This class builds upon the multi-execution aggregator, building a document producer per partition
    and draining their results entirely in order to create the result set relevant to the filters passed
    by the user.
    """

    def __init__(self, client, resource_link, options, partitioned_query_execution_info,
                 hybrid_search_query_info, response_hook, raw_response_hook):
        super(_HybridSearchContextAggregator, self).__init__(client, options)

        # use the routing provider in the client
        self._routing_provider = client._routing_map_provider
        self._client = client
        self._resource_link = resource_link
        self._partitioned_query_ex_info = partitioned_query_execution_info
        self._parameters = None
        # If the query uses parameters, we must save them to add them back to the component queries
        query_execution_info = getattr(self._partitioned_query_ex_info, "_query_execution_info", None)
        if query_execution_info:
            self._parameters = (
                query_execution_info.get("parameters")
                if isinstance(query_execution_info, dict)
                else getattr(query_execution_info, "parameters", None)
            )
        self._hybrid_search_query_info = hybrid_search_query_info
        self._final_results = []
        self._aggregated_global_statistics = None
        self._document_producer_comparator = None
        self._response_hook = response_hook
        self._raw_response_hook = raw_response_hook

    async def _run_hybrid_search(self):  # pylint: disable=too-many-branches, too-many-statements
        # Check if we need to run global statistics queries, and if so do for every partition in the container
        if self._hybrid_search_query_info['requiresGlobalStatistics']:
            # When FullTextScoreScope is "Local", use only target ranges for statistics.
            # When "Global" (default), use all ranges.
            full_text_score_scope = self._options.get(_FULL_TEXT_SCORE_SCOPE_KEY, _FULL_TEXT_SCORE_SCOPE_DEFAULT)
            use_all_ranges = full_text_score_scope != _FULL_TEXT_SCORE_SCOPE_LOCAL
            global_statistics_query = self._attach_parameters(self._hybrid_search_query_info['globalStatisticsQuery'])
            global_statistics_doc_producers = await self._collect_global_statistics(
                global_statistics_query, use_all_ranges
            )
            self._aggregate_global_statistics(global_statistics_doc_producers)

        # re-write the component queries if needed
        component_query_infos = self._hybrid_search_query_info['componentQueryInfos']
        if self._aggregated_global_statistics:
            rewritten_query_infos = _rewrite_query_infos(self._hybrid_search_query_info,
                                                         self._aggregated_global_statistics, self._parameters)
        else:
            rewritten_query_infos = component_query_infos

        drained_results, is_singleton = await self._collect_component_results(rewritten_query_infos)
        # If we only have one component query, we format the response and return with no further work
        if is_singleton:
            self._format_final_results(drained_results)
            return

        _rank_results(drained_results, self._hybrid_search_query_info)
        self._format_final_results(drained_results)

    def _attach_parameters(self, query):
        """Attach original query parameters (if any) without mutating the passed query object.

        :param query: The original query (string or dict) to which saved parameters should be attached.
        :type query: str or dict
        :return: The query with parameters attached. Returns the original object if no parameters are stored.
                 If the input was a string and parameters exist, a new dict is returned. If the input was a
                 dict without "parameters", a shallow copied dict with "parameters" added is returned.
        :rtype: str or dict
        """
        if not self._parameters:
            return query
        if isinstance(query, dict):
            if "parameters" not in query:
                new_query = dict(query)
                new_query["parameters"] = self._parameters
                return new_query
            return query
        return {"query": query, "parameters": self._parameters}

    async def _collect_global_statistics(self, query, target_all_ranges):
        pending = deque()
        for target_range, scope in await self._get_scoped_target_partition_key_ranges(target_all_ranges):
            pending.append((
                self._create_document_producer(target_range, query, scope),
                scope,
                0,
                0,
            ))

        completed_producers = []
        while pending:
            producer, scope, split_retry_count, stale_count = pending.popleft()
            try:
                await producer.peek()
                completed_producers.append(producer)
            except StopAsyncIteration:
                continue
            except exceptions.CosmosHttpResponseError as error:
                if not exceptions._partition_range_is_gone(error):
                    raise

                replacements = await self._get_replacement_producers(
                    producer, query, scope, split_retry_count, stale_count
                )
                if replacements is None:
                    raise
                pending.extendleft(reversed(replacements))

        return completed_producers

    async def _collect_component_results(self, rewritten_query_infos):
        pending = deque()
        target_scopes = await self._get_scoped_target_partition_key_ranges(False)
        for component_index, query_info in enumerate(rewritten_query_infos):
            query = query_info['rewrittenQuery']
            if self._parameters:
                query = _attach_parameters(query, self._parameters)
            for target_range, scope in target_scopes:
                pending.append((
                    self._create_document_producer(target_range, query, scope),
                    query,
                    component_index,
                    scope,
                    0,
                    0,
                ))

        results = []
        producer_count = 0
        while pending:
            producer, query, component_index, scope, split_retry_count, stale_count = pending.popleft()
            result_count_before_drain = len(results)
            try:
                if await _drain_producer(producer, results):
                    producer_count += 1
            except exceptions.CosmosHttpResponseError as error:
                if not exceptions._partition_range_is_gone(error):
                    raise
                if len(results) > result_count_before_drain:
                    producer_count += 1

                replacements = await self._get_replacement_producers(
                    producer, query, scope, split_retry_count, stale_count
                )
                if replacements is None:
                    raise
                pending.extendleft(
                    (replacement, query, component_index, replacement_scope, split_count, stale_count)
                    for replacement, replacement_scope, split_count, stale_count in reversed(replacements)
                )

        if producer_count > 1:
            results = _coalesce_duplicate_rids(results)
        return results, len(rewritten_query_infos) == 1

    def _create_document_producer(self, target_range, query, scope, continuation=None):
        query_range = scope
        if scope is not None:
            physical_range = routing_range.Range.PartitionKeyRangeToRange(target_range)
            if scope == {"minInclusive": physical_range.min, "maxExclusive": physical_range.max}:
                query_range = None
        return document_producer._DocumentProducer(
            target_range,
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

    async def _get_scoped_target_partition_key_ranges(self, target_all_ranges):
        target_ranges = await self._get_target_partition_key_range(target_all_ranges)
        if not target_ranges:
            return []

        if target_all_ranges or self._partitioned_query_ex_info is None:
            return [
                (target_range, self._get_physical_range_scope(target_range))
                for target_range in target_ranges
            ]

        query_ranges = []
        for range_as_dict in self._partitioned_query_ex_info.get_query_ranges():
            query_range = routing_range.Range.ParseFromDict(range_as_dict)
            if not query_range.isEmpty():
                query_ranges.append(query_range.to_normalized_range())

        scoped_ranges = []
        for target_range in target_ranges:
            physical_range = routing_range.Range.PartitionKeyRangeToRange(target_range)
            for query_range in query_ranges:
                lower = max(physical_range.min, query_range.min)
                upper = min(physical_range.max, query_range.max)
                if lower < upper:
                    scoped_ranges.append((
                        target_range,
                        {"minInclusive": lower, "maxExclusive": upper},
                    ))
        return scoped_ranges

    @staticmethod
    def _get_physical_range_scope(target_range):
        if "minInclusive" not in target_range or "maxExclusive" not in target_range:
            return None
        physical_range = routing_range.Range.PartitionKeyRangeToRange(target_range)
        return {"minInclusive": physical_range.min, "maxExclusive": physical_range.max}

    async def _get_replacement_producers(self, producer, query, scope, split_retry_count, stale_count):
        if scope is None:
            return None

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
                replacements.append((
                    target_range,
                    {"minInclusive": lower, "maxExclusive": upper},
                ))

        if not replacements:
            return None

        unchanged = (
            len(replacements) == 1
            and replacements[0][0]["id"] == producer.get_target_range()["id"]
            and replacements[0][1] == scope
        )
        if unchanged:
            if stale_count >= _MultiExecutionContextAggregator._MAX_STALE_ROUTING_RETRIES:
                return None
            stale_count += 1
            await self._client.pipeline_client._pipeline._transport.sleep(
                _jittered_backoff(_deterministic_backoff_for_attempt(stale_count))
            )
        else:
            if split_retry_count >= _MultiExecutionContextAggregator._MAX_REBUILD_SPLIT_RETRIES:
                return None
            split_retry_count += 1
            stale_count = 0

        continuation = producer.get_continuation()
        return [
            (
                self._create_document_producer(
                    target_range, query, replacement_scope, continuation
                ),
                replacement_scope,
                split_retry_count,
                stale_count,
            )
            for target_range, replacement_scope in replacements
        ]

    def _format_final_results(self, results):
        skip = self._hybrid_search_query_info['skip'] or 0
        take = self._hybrid_search_query_info['take']
        self._final_results = results[skip:skip + take]
        self._final_results.reverse()
        self._final_results = [item["payload"]["payload"] for item in self._final_results]

    def _aggregate_global_statistics(self, global_statistics_doc_producers):
        self._aggregated_global_statistics = {"documentCount": 0,
                                              "fullTextStatistics": None}
        for dp in global_statistics_doc_producers:
            self._aggregated_global_statistics["documentCount"] += dp._cur_item['documentCount']
            if self._aggregated_global_statistics["fullTextStatistics"] is None:
                self._aggregated_global_statistics["fullTextStatistics"] = dp._cur_item[
                    'fullTextStatistics']
            else:
                all_text_statistics = self._aggregated_global_statistics["fullTextStatistics"]
                curr_text_statistics = dp._cur_item['fullTextStatistics']
                assert len(all_text_statistics) == len(curr_text_statistics)
                for i, all_stats in enumerate(all_text_statistics):
                    curr_stats = curr_text_statistics[i]
                    assert len(all_stats['hitCounts']) == len(curr_stats['hitCounts'])
                    all_stats['totalWordCount'] += curr_stats['totalWordCount']
                    for j in range(len(all_text_statistics[i]['hitCounts'])):
                        all_text_statistics[i]['hitCounts'][j] += curr_text_statistics[i]['hitCounts'][j]

    async def __anext__(self):
        """Returns the next item result.

        :return: The next result.
        :rtype: dict
        :raises StopAsyncIteration: If no more results are left.
        """
        if len(self._final_results) > 0:
            res = self._final_results.pop()
            return res
        raise StopAsyncIteration

    async def fetch_next_block(self):
        raise NotImplementedError("You should use pipeline's fetch_next_block.")

    async def _get_target_partition_key_range(self, target_all_ranges):
        if target_all_ranges:
            feed_options = {}
            if Constants.ContainerRID in self._options:
                feed_options[Constants.ContainerRID] = self._options[Constants.ContainerRID]
            return [item async for item in self._client._ReadPartitionKeyRanges(
                collection_link=self._resource_link, feed_options=feed_options)]
        query_ranges = self._partitioned_query_ex_info.get_query_ranges()
        return await self._routing_provider.get_overlapping_ranges(
            self._resource_link,
            [routing_range.Range.ParseFromDict(range_as_dict) for range_as_dict in query_ranges],
            self._options
        )
