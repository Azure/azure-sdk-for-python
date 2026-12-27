# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Read a container's change feed one page at a time, for the async client."""
from azure.core.async_paging import AsyncList
from azure.core.utils import CaseInsensitiveDict

from ..._cosmos_responses import CosmosAsyncItemPaged
from ..._helpers._change_feed import OPERATION, ChangeFeedConfig, ChangeFeedPageState
from ._feed_paging import _FETCH


class AsyncChangeFeedPageIterator:
    # An empty page is returned before the iterator stops.
    def __init__(self, config, headers, continuation_token=None):
        token = config.token if continuation_token is None else continuation_token
        self.state = ChangeFeedPageState(config, headers, token)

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
                rows = await _FETCH[OPERATION](state, deadline, **state.config.tracing)
                if rows is not None:
                    break
        return AsyncList(rows)


def change_feed_pager(proxy, kwargs):
    config = ChangeFeedConfig(proxy, kwargs)
    headers = CaseInsensitiveDict()
    return CosmosAsyncItemPaged(
        config, headers, page_iterator_class=AsyncChangeFeedPageIterator, response_headers=headers
    )
