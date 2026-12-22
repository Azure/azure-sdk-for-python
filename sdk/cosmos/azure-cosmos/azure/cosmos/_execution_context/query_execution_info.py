# The MIT License (MIT)
# Copyright (c) 2014 Microsoft Corporation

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

"""Internal class for partitioned query execution info implementation in the Azure Cosmos database service.
"""

from azure.cosmos.documents import _DistinctType
from azure.cosmos._routing.routing_range import Range
from azure.cosmos.partition_key import _MinimumEffectivePartitionKeySuccessorString


def _next_epk(current, value):
    # The minimum EPK has no bytes to increment.
    return current.add_to_effective_partition_key(value, 1) if value else _MinimumEffectivePartitionKeySuccessorString


def _clip_partition_ranges(partitions, ranges):
    """Intersect sorted physical partitions and disjoint half-open logical ranges.

    :param partitions: Sorted physical partitions, each with "minInclusive"/"maxExclusive" keys.
    :type partitions: list[dict]
    :param ranges: Disjoint half-open logical ranges.
    :type ranges: list[~azure.cosmos._routing.routing_range.Range]
    :return: The clipped partition ranges, intersected with the logical ranges.
    :rtype: list[dict]
    """
    targets = []
    index = 0
    for partition in partitions:
        while index < len(ranges):
            logical = ranges[index]
            if logical.min >= partition["maxExclusive"]:
                break
            lower = max(logical.min, partition["minInclusive"])
            upper = min(logical.max, partition["maxExclusive"])
            if lower < upper:
                targets.append(dict(partition.items(), minInclusive=lower, maxExclusive=upper))
            if logical.max > partition["maxExclusive"]:
                break
            index += 1
    return targets


class _PartitionedQueryExecutionInfo(object):
    """Represents a wrapper helper for partitioned query execution info
    dictionary returned by the backend.
    """

    QueryInfoPath = "queryInfo"
    HasSelectValue = [QueryInfoPath, "hasSelectValue"]
    TopPath = [QueryInfoPath, "top"]
    OffsetPath = [QueryInfoPath, "offset"]
    LimitPath = [QueryInfoPath, "limit"]
    DistinctTypePath = [QueryInfoPath, "distinctType"]
    OrderByPath = [QueryInfoPath, "orderBy"]
    AggregatesPath = [QueryInfoPath, "aggregates"]
    QueryRangesPath = "queryRanges"
    RewrittenQueryPath = [QueryInfoPath, "rewrittenQuery"]
    HasNonStreamingOrderByPath = [QueryInfoPath, "hasNonStreamingOrderBy"]
    HybridSearchQueryInfoPath = "hybridSearchQueryInfo"

    def __init__(self, query_execution_info):
        """
        :param dict query_execution_info:
        """
        self._query_execution_info = query_execution_info

    def get_top(self):
        """Returns the top count (if any) or None.
        :returns: The top count.
        :rtype: int
        """
        return self._extract(_PartitionedQueryExecutionInfo.TopPath)

    def get_limit(self):
        """Returns the limit count (if any) or None.
        :returns: The limit count.
        :rtype: int
        """
        return self._extract(_PartitionedQueryExecutionInfo.LimitPath)

    def get_offset(self):
        """Returns the offset count (if any) or None.
        :returns: The offset count.
        :rtype: int
        """
        return self._extract(_PartitionedQueryExecutionInfo.OffsetPath)

    def get_distinct_type(self):
        """Returns the distinct type (if any) or None.
        :returns: The distinct type.
        :rtype: str
        """
        return self._extract(_PartitionedQueryExecutionInfo.DistinctTypePath)

    def get_order_by(self):
        """Returns order by items (if any) or None.
        :returns: The order by items.
        :rtype: list
        """
        return self._extract(_PartitionedQueryExecutionInfo.OrderByPath)

    def get_aggregates(self):
        """Returns aggregators (if any) or None.
        :returns: The aggregate items.
        :rtype: list
        """
        return self._extract(_PartitionedQueryExecutionInfo.AggregatesPath)

    def get_query_ranges(self):
        """Returns query partition ranges (if any) or None.
        :returns: The query ranges.
        :rtype: list
        """
        return self._extract(_PartitionedQueryExecutionInfo.QueryRangesPath)

    def _get_routing_ranges(self, scope):
        ranges = [Range.ParseFromDict(value) for value in self.get_query_ranges()]
        if scope is None:
            return ranges

        # Producers send inclusive start/exclusive end EPKs, even for point plans.
        scoped = []
        for current in ranges:
            if not Range.overlaps(current, scope):
                continue
            lower = max(scope.min, current.min)
            upper = min(scope.max, current.max)
            if not current.isMinInclusive and lower == current.min:
                lower = _next_epk(current, lower)
            if current.isMaxInclusive and upper < scope.max:
                upper = min(scope.max, _next_epk(current, upper))
            if lower < upper:
                scoped.append(Range(lower, upper, True, False))
        return scoped

    def get_target_ranges(self, provider, resource_link, options):
        scope = options.get("_query_scope")
        ranges = self._get_routing_ranges(scope)
        if not ranges:
            return []
        partitions = provider.get_overlapping_ranges(resource_link, ranges, options)
        return partitions if scope is None else _clip_partition_ranges(partitions, ranges)

    async def get_target_ranges_async(self, provider, resource_link, options):
        scope = options.get("_query_scope")
        ranges = self._get_routing_ranges(scope)
        if not ranges:
            return []
        partitions = await provider.get_overlapping_ranges(resource_link, ranges, options)
        return partitions if scope is None else _clip_partition_ranges(partitions, ranges)

    def get_rewritten_query(self):
        """Returns rewritten query or None (if any).
        :returns: The rewritten query.
        :rtype: str
        """
        rewrittenQuery = self._extract(_PartitionedQueryExecutionInfo.RewrittenQueryPath)
        if rewrittenQuery is not None:
            # Hardcode formattable filter to true for now
            rewrittenQuery = rewrittenQuery.replace("{documentdb-formattableorderbyquery-filter}", "true")
        return rewrittenQuery

    def get_non_streaming_order_by(self):
        """Returns if the query is a non-streaming order by query.
        :returns: Query is a non-streaming order by query.
        :rtype: bool
        """
        return self._extract(_PartitionedQueryExecutionInfo.HasNonStreamingOrderByPath)

    def has_hybrid_search_query_info(self):
        """Returns if the query is a hybrid search query.
        :returns: Query is a hybrid search query.
        :rtype: bool
        """
        return self._extract(_PartitionedQueryExecutionInfo.HybridSearchQueryInfoPath)

    def has_select_value(self):
        return self._extract(self.HasSelectValue)

    def has_top(self):
        return self.get_top() is not None

    def has_limit(self):
        return self.get_limit() is not None

    def has_offset(self):
        return self.get_offset() is not None

    def has_distinct_type(self):
        return self.get_distinct_type() != _DistinctType.NoneType

    def has_order_by(self):
        order_by = self.get_order_by()
        return order_by is not None and len(order_by) > 0

    def has_aggregates(self):
        aggregates = self.get_aggregates()
        return aggregates is not None and len(aggregates) > 0

    def has_rewritten_query(self):
        return self.get_rewritten_query() is not None

    def _extract(self, path):
        item = self._query_execution_info
        if isinstance(path, str):
            return item.get(path)

        for p in path:
            item = item.get(p)
            if item is None:
                return None
        return item
