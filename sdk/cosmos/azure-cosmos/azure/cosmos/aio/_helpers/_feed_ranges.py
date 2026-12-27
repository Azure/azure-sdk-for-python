# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Async versions of the feed-range operations."""
from __future__ import annotations

from copy import deepcopy
from typing import Any

from azure.core.async_paging import AsyncList

from ..._cosmos_responses import CosmosAsyncItemPaged
from ..._helpers._feed_ranges import (
    FeedRangesResult, diagnostics_log, read_request, finish, prepare_from_partition_key, prepare_read,
)


def read_feed_ranges(container, force_refresh: Any, kwargs: dict[str, Any]) -> CosmosAsyncItemPaged:
    connection = container.client_connection
    prepare_read(connection, force_refresh, kwargs)
    kwargs = dict(kwargs)
    result = FeedRangesResult()

    async def get_next(continuation_token):
        with result.fetch(continuation_token):
            if result.ranges is not None:
                return deepcopy(result.ranges)
            prepared, deadline, log = read_request(
                connection, container.container_link, force_refresh, kwargs)
            raw = await connection.item_client._send_raw_async(  # pylint: disable=protected-access
                connection, prepared, deadline, None, log, prepared.container_link, enforce_timeout=True)
            return result.keep(*finish(raw, prepared, deadline, log))

    async def extract_data(ranges):
        return None, AsyncList(ranges)

    return CosmosAsyncItemPaged(get_next, extract_data, response_headers=result.headers)


async def feed_range_from_partition_key(container, partition_key: Any) -> dict[str, Any]:
    connection = container.client_connection
    prepared = prepare_from_partition_key(container.container_link, partition_key)
    log = diagnostics_log(connection, {}, prepared)
    raw = await connection.item_client._send_raw_async(  # pylint: disable=protected-access
        connection, prepared, None, None, log, prepared.container_link)
    return finish(raw, prepared, None, log, connection)[1]
