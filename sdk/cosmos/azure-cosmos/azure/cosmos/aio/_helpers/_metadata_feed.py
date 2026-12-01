# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Page through database and container listings asynchronously."""

from typing import Any, Awaitable, Callable, Optional

from azure.core.async_paging import AsyncPageIterator
from azure.core.utils import CaseInsensitiveDict

from ..._backend.errors import BindingProtocolError
from ..._helpers._metadata_feed import MetadataFeedConfig, MetadataFeedPageState
from ..._operation_deadline import remaining_timeout, run_with_deadline
from ..._telemetry import trace_operation_async


class AsyncMetadataFeedPageIterator(AsyncPageIterator):
    """Return the pages of a database or container listing.

    Pages are checked the same way as in the sync pager.

    :param MetadataFeedConfig config: The listing that builds each page request.
    :param str continuation_token: Optional continuation token from an earlier page.
    """

    def __init__(self, config: MetadataFeedConfig, continuation_token: Optional[str] = None) -> None:
        self.state = MetadataFeedPageState(config, continuation_token)
        super().__init__(self._fetch, self._unpack, continuation_token=self.state.token)

    async def _unpack(self, value: Any) -> Any:
        return value

    async def __anext__(self) -> Any:
        """Fetch the next page. A failure, including cancellation, stops the pager.

        :return: The next page of rows.
        :rtype: Any
        """
        self.state.acquire()
        try:
            return await super().__anext__()
        except StopAsyncIteration:
            raise
        except BaseException:
            self.state.failed = True
            raise
        finally:
            self.state.lock.release()

    async def _fetch(self, _token: Optional[str]) -> Any:
        """Fetch pages until one has rows or the listing ends.

        Empty pages are skipped. Each page is read before the response hook is
        called, and the hook is called synchronously.

        :param str _token: Unused; the page state keeps the continuation token.
        :return: The next continuation token and the rows.
        :rtype: tuple
        """
        state = self.state
        if state.done:
            raise StopAsyncIteration
        deadline = state.config.deadline()

        async def fetch() -> Any:
            if not state.config.rust:
                headers = CaseInsensitiveDict()
                rows = await state.config.legacy_page(state.token, deadline, headers)
                return rows, headers
            pages = state.config.backend.execute_pages(
                state.config.prepared(state.token, deadline),
                deadline=deadline,
            )
            try:
                page = await pages.__anext__()
            except StopAsyncIteration as error:
                raise BindingProtocolError("No page was returned for this request.") from error
            finally:
                await pages.aclose()
            return state.parse(page)

        async def fetch_and_accept(_owner: Any, **_tracing_kwargs: Any) -> list[Any]:
            remaining_timeout(deadline)
            response = await run_with_deadline(fetch, deadline)
            return state.accept(response, deadline)

        fetch_page: Callable[..., Awaitable[list[Any]]] = fetch_and_accept
        if state.config.telemetry_owner is not None:
            fetch_page = trace_operation_async(
                binding_operation=state.config.binding_operation,
                operation_name=state.config.operation,
                name_of_span=f"{state.config.owner_name}.{state.config.operation}.fetch",
            )(fetch_page)
        while True:
            rows = await fetch_page(state.config.telemetry_owner, **state.config.recording_options.kwargs)
            if rows:
                return state.token, rows
            if state.done:
                self.continuation_token = None
                raise StopAsyncIteration
