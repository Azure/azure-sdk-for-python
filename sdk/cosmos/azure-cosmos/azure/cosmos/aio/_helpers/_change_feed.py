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
        self._pages = None
        self._items = AsyncList(())
        self._finished = False

    async def __anext__(self):
        if self._finished:
            raise StopAsyncIteration
        if self._pages is None:
            self._pages = self.by_page()
        async for row in self._items:
            return row
        self._pages.state.start_progress_check()
        async for page in self._pages:
            self._items = page
            async for row in self._items:
                return row
            if self._pages.state.caught_up():
                break
        self._finished = True
        self._pages = None
        raise StopAsyncIteration


def change_feed_pager(proxy, kwargs):
    config = ChangeFeedConfig(proxy, kwargs)
    headers = CaseInsensitiveDict()
    return _AsyncChangeFeedItems(
        config, headers, page_iterator_class=AsyncChangeFeedPageIterator, response_headers=headers
    )
