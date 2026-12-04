# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Read container items one page at a time during asynchronous iteration."""

from typing import Any, AsyncIterator, Optional

from azure.core.async_paging import AsyncList
from azure.core.utils import CaseInsensitiveDict

from ..._cosmos_responses import CosmosAsyncItemPaged
from ..._helpers._read_all_items import ReadAllConfig, ReadAllPageState
from ..._operation_deadline import run_with_deadline
from ..._telemetry import trace_operation_async


@trace_operation_async(
    binding_operation="read_all_items",
    operation_name="read_all_items",
    name_of_span="ContainerProxy.read_all_items.fetch",
)
async def _fetch_rust_page(
    config: ReadAllConfig, state: ReadAllPageState, deadline: Optional[float], **_tracing_kwargs: Any
) -> Optional[list[dict[str, Any]]]:
    """Fetch one read_all_items page.

    :param ReadAllConfig config: The checked options.
    :param ReadAllPageState state: The iterator's progress; it is updated with the page.
    :param float or None deadline: The time (monotonic clock) by which the page must be delivered.
    The tracing decorator reads the other keywords (``_tracing_kwargs``).
    :return: The rows to deliver, or None when the page was empty and another fetch is needed.
    :rtype: list[dict[str, Any]] or None
    """
    async def fetch_one() -> list[dict[str, Any]]:
        pages = config.adapter.execute_pages(config.prepared(None, state.cursor, deadline), deadline=deadline)
        try:
            page = await pages.__anext__()
        except StopAsyncIteration as error:
            raise RuntimeError("read_all_items ended before the expected page was returned.") from error
        finally:
            close = getattr(pages, "aclose", None)
            if close is not None:
                await close()
        return state.parse(page)

    rows = await run_with_deadline(fetch_one, deadline)
    return state.finish(rows, deadline)[1] if rows or state.is_done() else None


class AsyncReadAllPageIterator(AsyncIterator[AsyncIterator[dict[str, Any]]]):
    """Return read_all_items pages one at a time; a second fetch while one is running raises."""

    def __init__(
        self, config: ReadAllConfig, headers: CaseInsensitiveDict, continuation_token: Optional[str] = None
    ) -> None:
        self.state = ReadAllPageState(config, headers, continuation_token)

    @property
    def continuation_token(self) -> None:
        raise ValueError("read_all_items cannot be resumed from a continuation token; continue using this iterator.")

    async def __anext__(self) -> AsyncIterator[dict[str, Any]]:
        state = self.state
        if state.done:
            raise StopAsyncIteration
        state.acquire_fetch_lock()
        try:
            config = state.config
            deadline = config.deadline()
            state.begin()
            while True:
                rows = await _fetch_rust_page(config, state, deadline, **config.recording_options.kwargs)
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


def read_all_items(proxy: Any, kwargs: dict[str, Any]) -> CosmosAsyncItemPaged:
    """Check the read_all_items options and return a pager; pages are fetched during async iteration.

    :param Any proxy: The async container proxy to read.
    :param dict[str, Any] kwargs: The caller's read_all_items keywords.
    :return: A pager over all items in the container.
    :rtype: ~azure.core.async_paging.AsyncItemPaged
    """
    config = ReadAllConfig(proxy, kwargs)
    headers = CaseInsensitiveDict()
    return CosmosAsyncItemPaged(config, headers, page_iterator_class=AsyncReadAllPageIterator, response_headers=headers)
