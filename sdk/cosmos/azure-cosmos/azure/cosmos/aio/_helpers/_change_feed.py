# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Read a container's change feed one page at a time, for the async client."""
from azure.core.async_paging import AsyncList
from azure.core.utils import CaseInsensitiveDict

from ..._cosmos_responses import CosmosAsyncItemPaged
from ..._helpers._change_feed import OPERATION, ChangeFeedConfig, ChangeFeedPageState
from ._feed_paging import _FETCH


class AsyncChangeFeedPageIterator:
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
        with state.fetching() as deadline:
            if state.done:
                raise StopAsyncIteration
            rows = await _FETCH[OPERATION](state, deadline, **state.config.tracing)
        return AsyncList(rows)


class _AsyncChangeFeedItems(CosmosAsyncItemPaged):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._items = None

    @staticmethod
    async def _read_items(pages):
        async for page in pages:
            empty = True
            async for row in page:
                empty = False
                yield row
            if empty and pages.state.caught_up():
                return

    async def __anext__(self):
        if self._items is None:
            self._items = self._read_items(self.by_page())
        return await self._items.__anext__()


def change_feed_pager(proxy, kwargs):
    config = ChangeFeedConfig(proxy, kwargs)
    headers = CaseInsensitiveDict()
    return _AsyncChangeFeedItems(
        config, headers, page_iterator_class=AsyncChangeFeedPageIterator, response_headers=headers
    )
