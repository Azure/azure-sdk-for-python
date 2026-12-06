# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
from azure.core.async_paging import AsyncList
from azure.core.tracing.decorator_async import distributed_trace_async
from azure.core.utils import CaseInsensitiveDict

from ..._backend._item_telemetry import capture_item_caller
from ..._cosmos_responses import CosmosAsyncItemPaged
from ..._helpers._feed_paging import FeedPageState
from ..._helpers._feed_request import FeedConfig


async def _fetch(state, deadline, **_tracing_options):
    response = await state.config.client.fetch_feed_page_async(state, deadline)
    return state.consume(response, deadline)


_FETCH = {op: capture_item_caller(distributed_trace_async(name_of_span=f"ContainerProxy.{op}.fetch")(_fetch))
          for op in ("query_items", "read_all_items", "query_items_change_feed")}


class AsyncFeedPageIterator:
    def __init__(self, config, headers, continuation_token=None):
        self.state = FeedPageState(config, headers, config.token if continuation_token is None else continuation_token)

    @property
    def continuation_token(self):
        return self.state.continuation_token

    def __aiter__(self):
        return self

    async def __anext__(self):
        state = self.state
        if state.done:
            raise StopAsyncIteration
        with state.fetching() as deadline:
            while True:
                rows = await _FETCH[state.config.operation](state, deadline, **state.config.tracing)
                if rows is not None:
                    break
        if not rows:
            raise StopAsyncIteration
        return AsyncList(rows)


def feed_pager(proxy, kwargs, operation):
    config = FeedConfig(proxy, kwargs, operation)
    headers = CaseInsensitiveDict()
    return CosmosAsyncItemPaged(config, headers, page_iterator_class=AsyncFeedPageIterator, response_headers=headers)
