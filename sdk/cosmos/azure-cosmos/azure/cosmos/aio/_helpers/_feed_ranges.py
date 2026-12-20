# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Async versions of the feed-range operations."""
from __future__ import annotations

from copy import deepcopy
from typing import Any

from azure.core.async_paging import AsyncList

from ..._cosmos_responses import CosmosAsyncItemPaged, CosmosDict
from ..._helpers._feed_ranges import (
    FeedRangesResult, read_request, finish, prepare_from_partition_key, prepare_read,
)
from ..._backend.item_client import OperationContext


def read_feed_ranges(container, force_refresh: Any, kwargs: dict[str, Any]) -> CosmosAsyncItemPaged:
    connection = container.client_connection
    prepare_read(connection, force_refresh, kwargs)
    kwargs = dict(kwargs)
    result = FeedRangesResult()

    async def get_next(continuation_token):
        with result.fetch(continuation_token):
            if result.ranges is not None:
                return deepcopy(result.ranges)
            prepared, deadline, context = read_request(
                connection, container.container_link, force_refresh, kwargs)
            raw = await connection.item_client._send_raw_async(  # pylint: disable=protected-access
                connection, prepared, deadline, context, enforce_timeout=True)
            return result.keep(*finish(raw, prepared, deadline, context))

    async def extract_data(ranges):
        return None, AsyncList(ranges)

    return CosmosAsyncItemPaged(get_next, extract_data, response_headers=result.headers)


async def feed_range_from_partition_key(container, partition_key: Any) -> CosmosDict:
    connection = container.client_connection
    prepared = prepare_from_partition_key(container.container_link, partition_key)
    context = OperationContext(prepared.op)
    raw = await connection.item_client._send_raw_async(  # pylint: disable=protected-access
        connection, prepared, None, context)
    response, result = finish(raw, prepared, None, context, connection)
    return CosmosDict(result, response_headers=response.headers)
