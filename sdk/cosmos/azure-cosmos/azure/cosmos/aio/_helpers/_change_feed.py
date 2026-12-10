# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Read change-feed pages asynchronously, starting with the first iteration."""

from typing import Any, Optional

from azure.core.async_paging import AsyncPageIterator
from azure.core.utils import CaseInsensitiveDict

from ..._cosmos_responses import CosmosAsyncItemPaged
from ..._helpers._change_feed import ChangeFeedConfig, ChangeFeedPageState
from ..._operation_deadline import run_with_deadline
from ..._telemetry import trace_operation_async


@trace_operation_async(
    binding_operation="query_items_change_feed",
    operation_name="query_items_change_feed",
    name_of_span="ContainerProxy.query_items_change_feed.fetch",
)
async def _fetch_rust_page(
    config: ChangeFeedConfig, state: ChangeFeedPageState, deadline: Optional[float], **_tracing_kwargs: Any
) -> Optional[tuple[Optional[str], list[dict[str, Any]]]]:
    """Fetch one response and return its page.

    Returns None when the response was the empty first response of a time-based
    feed, so the caller fetches again.

    :param ChangeFeedConfig config: The settings of this change-feed call.
    :param ChangeFeedPageState state: The progress of this page iterator.
    :param float or None deadline: The time limit for the whole page, as a monotonic clock value.
    :return: The continuation token and rows of the page, or None to fetch again.
    :rtype: tuple[str or None, list[dict]] or None
    """

    async def fetch_one() -> list[dict[str, Any]]:
        pages = config.adapter.execute_pages(state.prepared_page(deadline), deadline=deadline)
        try:
            page = await pages.__anext__()
        except StopAsyncIteration as error:
            raise RuntimeError("The change feed ended before the expected page was returned.") from error
        finally:
            await pages.aclose()
        return state.parse(page)

    rows = await run_with_deadline(fetch_one, deadline)
    return None if state.poll_again else state.finish(rows, deadline)


class AsyncChangeFeedPageIterator(AsyncPageIterator):
    """Async page iterator for ``query_items_change_feed``.

    Only one page fetch can run at a time. After a retryable setup error, try again
    with the same iterator. If the iterator is no longer usable, start a new one
    from the last continuation token you received.
    """

    def __init__(
        self,
        config: ChangeFeedConfig,
        headers: CaseInsensitiveDict,
        continuation_token: Optional[str] = None,
    ) -> None:
        token = continuation_token if continuation_token is not None else config.options.get("continuation")
        self.state = ChangeFeedPageState(config, headers, token)
        super().__init__(self._fetch, self._unpack, continuation_token=token)

    async def _unpack(self, value: tuple[Optional[str], list[dict[str, Any]]]) -> Any:
        # Pass through the continuation token and rows for the page iterator.
        return value

    async def _fetch(self, _token: Optional[str]) -> tuple[Optional[str], list[dict[str, Any]]]:
        """Fetch the next page.

        The first page of a time-based feed can need a second fetch; both fetches
        share one time limit.

        :param str or None _token: Not used; the iterator state holds the position.
        :return: The continuation token and rows of the page.
        :rtype: tuple[str or None, list[dict]]
        """
        state = self.state
        if state.done:
            raise StopAsyncIteration
        state.acquire_fetch_lock()
        try:
            config, deadline = state.config, state.config.deadline()
            state.begin()
            while True:
                result = await _fetch_rust_page(config, state, deadline, **config.recording_options.kwargs)
                if result is not None:
                    return result
        except BaseException as error:
            state.invalidate(error)
            raise
        finally:
            state.lock.release()


def query_items_change_feed(proxy: Any, kwargs: dict[str, Any]) -> CosmosAsyncItemPaged:
    """Return an async change-feed pager. No request is sent until the first page is read.

    :param Any proxy: The container proxy.
    :param dict[str, Any] kwargs: The change-feed keywords; this function removes the ones it uses.
    :return: An async change-feed pager.
    :rtype: ~azure.core.async_paging.AsyncItemPaged
    """
    config = ChangeFeedConfig(proxy, kwargs)
    headers = CaseInsensitiveDict()
    return CosmosAsyncItemPaged(
        config,
        headers,
        page_iterator_class=AsyncChangeFeedPageIterator,
        response_headers=headers,
    )
