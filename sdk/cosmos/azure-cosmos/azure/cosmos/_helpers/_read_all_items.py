# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Return every item in a container, one page at a time.

read_all_items has no continuation token; to continue, keep using the same
iterator.
"""

from __future__ import annotations

from typing import Any, Iterator, Mapping, Optional

from azure.core.utils import CaseInsensitiveDict

from .._backend.contracts import BackendPage
from .._cosmos_responses import CosmosItemPaged
from .._telemetry import trace_operation
from ._feed_paging import ClientFeedConfig, FeedPageState
from ._response_parse import validate_response_hook_is_synchronous


def validate_read_all_continuation_token(token: Optional[str]) -> None:
    """Reject any continuation token; read_all_items cannot resume from one.

    :param str or None token: The token passed by the caller, or None.
    :return: None.
    :rtype: None
    :raises ValueError: A token was passed.
    """
    if token is not None:
        raise ValueError("read_all_items does not support continuation tokens; continue using the same iterator.")


class ReadAllConfig(ClientFeedConfig):
    """The checked options of one read_all_items call; continuation tokens are rejected."""

    def __init__(self, proxy: Any, kwargs: dict[str, Any]) -> None:
        supplied = [kwargs[name] for name in ("request_options", "feed_options") if kwargs.get(name) is not None]
        if any(not isinstance(options, Mapping) for options in supplied):
            raise TypeError("read_all_items options must be a mapping or None.")
        if "partition_key" in kwargs or any("partitionKey" in options for options in supplied):
            raise TypeError("read_all_items reads the whole container; use query_items with partition_key instead.")
        super().__init__(proxy, kwargs, operation="read_all_items")
        validate_response_hook_is_synchronous(self.hook, "read_all_items")
        validate_read_all_continuation_token(self.options.get("continuation"))
        # Check exclusions even when a keyword or another dictionary overrides the supplied value.
        for options in supplied:
            # None, or False for availability_strategy, means the option is not set.
            options = {
                key: value for key, value in options.items()
                if not (key == "availabilityStrategy" and (value is None or value is False))
            }
            self._validate_option_mapping({}, options, supports_cache_staleness=True)
            validate_read_all_continuation_token(options.get("continuation"))
        if self.hook:
            clear = getattr(self.hook, "clear", None)
            if callable(clear):
                clear()


class ReadAllPageState(FeedPageState):
    """Use the cursor's has_more flag to tell when all items have been read."""

    config: ReadAllConfig
    PAGER_NAME = "read_all_items"
    FAILED_MESSAGE = "read_all_items pager failed; call read_all_items again to start from the beginning."

    def __init__(self, config: ReadAllConfig, headers: CaseInsensitiveDict, token: Optional[str]) -> None:
        validate_read_all_continuation_token(token)
        super().__init__(config, headers, None)
        self.more = True

    def parse(self, page: BackendPage) -> list[dict[str, Any]]:
        """Turn one page into rows and save whether more pages follow.

        :param BackendPage page: The page response to parse.
        :return: The rows of the page.
        :rtype: list[dict[str, Any]]
        :raises RuntimeError: The page has a continuation token or does not say whether more pages follow.
        """
        rows = super().parse(page)
        if page.continuation is not None or not isinstance(page.has_more, bool):
            raise RuntimeError("The read_all_items response contained invalid paging information.")
        self.more = page.has_more
        return rows

    def is_done(self) -> bool:
        return not self.more


@trace_operation(
    binding_operation="read_all_items",
    operation_name="read_all_items",
    name_of_span="ContainerProxy.read_all_items.fetch",
)
def _fetch_rust_page(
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
    pages = config.adapter.execute_pages(config.prepared(None, state.cursor, deadline), deadline=deadline)
    try:
        page = next(pages)
    except StopIteration as error:
        raise RuntimeError("read_all_items ended before the expected page was returned.") from error
    finally:
        close = getattr(pages, "close", None)
        if close is not None:
            close()
    rows = state.parse(page)
    return state.finish(rows, deadline)[1] if rows or state.is_done() else None


class ReadAllPageIterator(Iterator[Iterator[dict[str, Any]]]):
    """Return read_all_items pages one at a time, keeping the cursor between pages.

    The timeout applies to each page fetch separately; time the caller
    spends on a page does not count.
    """

    def __init__(
        self, config: ReadAllConfig, headers: CaseInsensitiveDict, continuation_token: Optional[str] = None
    ) -> None:
        self.state = ReadAllPageState(config, headers, continuation_token)

    @property
    def continuation_token(self) -> None:
        raise ValueError("read_all_items cannot be resumed from a continuation token; continue using this iterator.")

    def __next__(self) -> Iterator[dict[str, Any]]:
        state = self.state
        if state.done:
            raise StopIteration
        state.acquire_fetch_lock()
        try:
            config = state.config
            deadline = config.deadline()
            state.begin()
            while True:
                rows = _fetch_rust_page(config, state, deadline, **config.recording_options.kwargs)
                if rows is not None:
                    break
        except BaseException as error:
            state.invalidate(error)
            raise
        finally:
            state.lock.release()
        if not rows and state.done:
            raise StopIteration
        return iter(rows)


def read_all_items(proxy: Any, kwargs: dict[str, Any]) -> CosmosItemPaged:
    """Check the read_all_items options and return a pager; pages are fetched during iteration.

    :param Any proxy: The container proxy to read.
    :param dict[str, Any] kwargs: The caller's read_all_items keywords.
    :return: A pager over all items in the container.
    :rtype: ~azure.cosmos.CosmosItemPaged
    """
    config = ReadAllConfig(proxy, kwargs)
    headers = CaseInsensitiveDict()
    return CosmosItemPaged(config, headers, page_iterator_class=ReadAllPageIterator, response_headers=headers)
