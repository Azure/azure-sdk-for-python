# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Fetch item query results one page at a time during asynchronous iteration."""

from typing import Any, AsyncIterator, Optional

from azure.core.async_paging import AsyncList
from azure.core.utils import CaseInsensitiveDict

from ..._cosmos_responses import CosmosAsyncItemPaged
from ..._helpers._query_items import QueryConfig, QueryPageState
from ..._operation_deadline import run_with_deadline
from ..._telemetry import trace_operation_async


@trace_operation_async(
    binding_operation="query_items",
    operation_name="query_items",
    name_of_span="ContainerProxy.query_items.fetch",
)
async def _fetch_rust_page(
    config: QueryConfig, state: QueryPageState, deadline: Optional[float], **_tracing_kwargs: Any
) -> Optional[list[Any]]:
    """Fetch one query page.

    :param QueryConfig config: The checked query inputs.
    :param QueryPageState state: The iterator's progress; it is updated with the page.
    :param float or None deadline: The time (monotonic clock) by which the page must be delivered.
    The tracing decorator reads the other keywords (``_tracing_kwargs``).
    :return: The rows to deliver, or None when the page was empty and another fetch is needed.
    :rtype: list[Any] or None
    """
    previous = state.token

    async def fetch_one() -> list[Any]:
        pages = config.backend.execute_pages(
            config.prepared(state.token, state.cursor, deadline),
            deadline=deadline,
        )
        try:
            page = await pages.__anext__()
        except StopAsyncIteration as error:
            raise RuntimeError("The query ended before the expected page was returned.") from error
        finally:
            await pages.aclose()
        return state.parse(page)

    rows = await run_with_deadline(fetch_one, deadline)
    return state.finish_response(rows, previous, deadline)


class AsyncQueryPageIterator(AsyncIterator[AsyncIterator[Any]]):
    """Return query pages one at a time; a second fetch while one is running raises."""

    def __init__(
        self,
        config: QueryConfig,
        headers: CaseInsensitiveDict,
        continuation_token: Optional[str] = None,
    ) -> None:
        token = continuation_token if continuation_token is not None else config.options.get("continuation")
        self.state = QueryPageState(config, headers, token)

    @property
    def continuation_token(self) -> Optional[str]:
        """Return the last delivered continuation token, not progress from a pending fetch.

        Some queries cannot be resumed from a token. For them this property
        raises, but iteration can continue.

        :return: The continuation token of the last delivered page.
        :rtype: str or None
        :raises NotImplementedError: This query cannot be resumed from a token.
        """
        if not self.state.resumable:
            raise NotImplementedError(
                "This query cannot be resumed from a continuation token; continue using this iterator."
            )
        return self.state.last_delivered_continuation_token

    async def __anext__(self) -> Any:
        """Fetch pages until one has rows or the query ends.

        Responses skipped during this fetch share one deadline. A missing token
        does not end the query; the page must indicate that no results remain.
        The response hook runs before the iterator publishes the new token.

        :return: An async iterator over the next accepted page's rows.
        :rtype: AsyncIterator[Any]
        """
        state = self.state
        if state.done:
            raise StopAsyncIteration
        state.acquire_fetch_lock()
        try:
            deadline = state.config.deadline()
            state.begin()

            while True:
                rows = await _fetch_rust_page(state.config, state, deadline, **state.config.recording_options.kwargs)
                if rows is not None:
                    break
        except BaseException as error:
            state.invalidate(error)
            raise
        finally:
            state.lock.release()
        if not rows and state.done:
            raise StopAsyncIteration
        return AsyncList(rows)


def query_items(proxy: Any, kwargs: dict[str, Any]) -> CosmosAsyncItemPaged:
    """Check the query inputs and return a pager; pages are fetched during async iteration.

    :param Any proxy: The async container proxy to query.
    :param dict[str, Any] kwargs: The caller's query_items keywords.
    :return: A pager over the query results.
    :rtype: ~azure.core.async_paging.AsyncItemPaged
    """
    config = QueryConfig(proxy, kwargs)
    headers = CaseInsensitiveDict()
    return CosmosAsyncItemPaged(
        config,
        headers,
        page_iterator_class=AsyncQueryPageIterator,
        response_headers=headers,
    )
