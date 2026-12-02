# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Query items one page at a time. Each iterator tracks its own cursor and exposes
continuation only for pages it has delivered.
"""

from __future__ import annotations

from collections.abc import Sequence
from copy import deepcopy
from dataclasses import replace
import os
from typing import TYPE_CHECKING, Any, Iterator, Optional
from uuid import uuid4

from azure.core.exceptions import AzureError
from azure.core.utils import CaseInsensitiveDict

from .. import _utils, http_constants
from .._availability_strategy_config import _validate_request_hedging_strategy
from .._backend.constants import is_rust_backend
from .._backend.contracts import QueryScope, PreparedPageRequest, BackendPage
from .._backend._immutable import freeze_json
from .._backend.operations import OP_QUERY_ITEMS
from .._backend.partition_key_input import BindingPartitionKey
from .._cosmos_responses import CosmosItemPaged
from .._operation_deadline import remaining_timeout
from .._constants import _Constants as Constants
from .._query_advisor import get_query_advice_info
from .._telemetry import trace_operation
from ..exceptions import _cross_partition_disabled_error
from ._partition_key import query_partition_key_components
from ._feed_paging import ClientFeedConfig, FeedPageState, normalize_feed_range
from ._read_items import partition_key_components
from ._wire_encoding import serialize_body_to_bytes
from ._request_settings import normalize_query_specification
from ._response_parse import validate_response_hook_is_synchronous

_QUERY_OPTIONS = {
    "populate_query_metrics": "populateQueryMetrics",
    "populate_index_metrics": "populateIndexMetrics",
    "populate_query_advice": "populateQueryAdvice",
    "enable_scan_in_query": "enableScanInQuery",
}


def uses_rust(proxy: Any) -> bool:
    """Return whether the container uses the Rust backend.

    :param proxy: Container whose backend is checked.
    :type proxy: Any
    :return: True if the selected backend is Rust.
    :rtype: bool
    """
    # A proxy without a client context uses the selection stored on its connection.
    context = proxy._client_context  # pylint: disable=protected-access
    backend = (
        context.adapter if context is not None
        else proxy.client_connection._backend  # pylint: disable=protected-access
    )
    return is_rust_backend(backend)


def reject_rust_continuation_token(kwargs: dict[str, Any]) -> None:
    """Reject query and change-feed token formats that the legacy query path cannot use.

    :param kwargs: Query arguments that may contain a continuation token.
    :type kwargs: dict[str, Any]
    """
    options = kwargs.get("request_options", kwargs.get("feed_options", {})) or {}
    token = kwargs.get("continuation", options.get("continuation"))
    if isinstance(token, str) and token.startswith(("q1.", "c1.", "c2.", "cf1.")):
        raise ValueError("query_items continuation belongs to an incompatible backend.")


def validate_query_continuation(token: Optional[str]) -> None:
    """Check a continuation token passed to query_items.

    :param str or None token: The token, or None to start from the beginning.
    :return: None.
    :rtype: None
    :raises ValueError: The token is not a string, or it starts with "q1." or "cf1."
        (a change-feed token or a format this SDK no longer uses).
    """
    if token is not None and (not isinstance(token, str) or token.startswith(("q1.", "cf1."))):
        raise ValueError("query_items cannot use this continuation token; pass a token returned by query_items.")


if TYPE_CHECKING:
    from azure.cosmos._rust import _ItemFeedCursor


class QueryConfig(ClientFeedConfig):
    """The checked inputs of one query_items call, shared by all of its page iterators."""

    def __init__(self, proxy: Any, kwargs: dict[str, Any]) -> None:
        self.query, self.parameters = normalize_query_specification(
            kwargs.pop("query", None),
            kwargs.pop("parameters", None),
            operation="query_items",
        )
        options = deepcopy(
            kwargs.pop("request_options", kwargs.pop("feed_options", {})) or {}
        )
        for public, internal in _QUERY_OPTIONS.items():
            if (value := kwargs.pop(public, None)) is not None:
                options[internal] = value
            if (
                internal in options
                and options[internal] is not None
                and not isinstance(options[internal], bool)
            ):
                raise TypeError(f"{public} must be a bool or None.")
        key = options.pop("partitionKey", None)
        if (explicit_key := kwargs.pop("partition_key", None)) is not None:
            key = explicit_key
        feed = kwargs.pop("feed_range", None)
        _utils.verify_exclusive_arguments(
            ["feed_range", "partition_key"], feed_range=feed, partition_key=key
        )
        empty_key = (
            isinstance(key, Sequence)
            and not isinstance(key, (str, bytes, bytearray))
            and not key
        )
        partition = None
        if key is not None and not empty_key:
            components = partition_key_components(key)
            if len(components) > 3:
                raise ValueError(
                    "Query partition keys support at most three components."
                )
            partition = query_partition_key_components(components)
        interval = normalize_feed_range(feed) if feed is not None else None
        cross = options.pop("enableCrossPartitionQuery", None)
        if (explicit_cross := kwargs.pop("enable_cross_partition_query", None)) is not None:
            cross = explicit_cross
        if cross is not None and not isinstance(cross, bool):
            raise TypeError("enable_cross_partition_query must be a bool or None.")
        if empty_key and cross is not True:
            raise _cross_partition_disabled_error()
        self.partition_key = partition or BindingPartitionKey("cross_partition")
        self.scope = QueryScope(
            feed_range=(interval[0], interval[1]) if interval is not None else None,
            allow_cross_partition=cross is not False,
        )
        limit = options.pop("responseContinuationTokenLimitInKb", None)
        if (explicit_limit := kwargs.pop("continuation_token_limit", None)) is not None:
            limit = explicit_limit
        if limit is not None:
            if isinstance(limit, bool) or not isinstance(limit, int) or limit < 0:
                raise ValueError(
                    "continuation_token_limit must be a nonnegative integer."
                )
            if limit:
                options["responseContinuationTokenLimitInKb"] = limit
        scope = options.pop("fullTextScoreScope", None)
        if (explicit_scope := kwargs.pop("full_text_score_scope", None)) is not None:
            scope = explicit_scope
        if scope is not None and scope not in ("Local", "Global"):
            raise ValueError("full_text_score_scope must be 'Local' or 'Global'.")
        self.full_text_score_scope = scope
        options["correlatedActivityId"] = str(uuid4())
        kwargs["request_options"] = options
        super().__init__(proxy, kwargs, operation=OP_QUERY_ITEMS)
        validate_response_hook_is_synchronous(self.hook, OP_QUERY_ITEMS)
        self._prepare_query_settings()
        payload: dict[str, Any] = {"query": self.query}
        if self.parameters:
            payload["parameters"] = list(self.parameters)
        self.query_body = serialize_body_to_bytes(payload, allow_nan=False)
        self.parameters = freeze_json(self.parameters)
        validate_query_continuation(self.options.get("continuation"))
        # Keep both limits as text. azure.cosmos._rust reads each one only when the query
        # plan needs it, so a bad value fails only for queries that use it.
        self.hybrid_search_max_items = os.environ.get(
            Constants.HS_MAX_ITEMS_CONFIG, str(Constants.HS_MAX_ITEMS_CONFIG_DEFAULT)
        )
        self.vector_search_max_items = os.environ.get(Constants.MAX_ITEM_BUFFER_VS_CONFIG)
        if self.hook:
            clear = getattr(self.hook, "clear", None)
            if callable(clear):
                clear()

    def _prepare_query_settings(self) -> None:
        """Finish the availability strategy and page size, and reject reserved headers.

        availability_strategy=True uses the client's threshold. An x-ms-max-item-count
        header in initial_headers sets the page size only when max_item_count is not set.

        :return: None.
        :rtype: None
        :raises TypeError: initial_headers sets a query routing, paging or planning header.
        """
        strategy = self.options.get("availabilityStrategy")
        if strategy is not None:
            if not isinstance(strategy, (bool, dict)):
                raise TypeError("availability_strategy must be a bool, dict, or None.")
            if strategy is True and self.backend._client_config is not None:  # pylint: disable=protected-access
                threshold = self.backend._client_config.hedging_threshold_ms  # pylint: disable=protected-access
                if threshold is not None:
                    strategy = {"threshold_ms": threshold}
            self.options["availabilityStrategy"] = _validate_request_hedging_strategy(strategy)
        initial = self.options.get("initialHeaders") or {}
        # The last x-ms-max-item-count header wins; it is removed from the headers either way.
        raw_counts = [name for name in initial if name.lower() == "x-ms-max-item-count"]
        if raw_counts:
            raw_count = initial[raw_counts[-1]]
            initial = {name: value for name, value in initial.items() if name not in raw_counts}
            self.options["initialHeaders"] = initial
            if self.options.get("maxItemCount") is None:
                try:
                    count = int(raw_count)
                except (TypeError, ValueError) as error:
                    raise ValueError("x-ms-max-item-count must be an integer.") from error
                if count == 0 or count < -1:
                    raise ValueError("x-ms-max-item-count must be a positive integer or -1.")
                self.options["maxItemCount"] = count
        if any(
            name.lower()
            in {
                "x-ms-start-epk",
                "x-ms-end-epk",
                "x-ms-cosmos-supported-query-features",
                "x-ms-cosmos-query-version",
                "x-ms-documentdb-responsecontinuationtokenlimitinkb",
            }
            for name in initial
        ):
            raise TypeError(
                "query_items cannot set query routing, paging or planning headers in initial_headers; "
                "the SDK sets these headers itself."
            )

    def prepared(
        self,
        token: Optional[str],
        cursor: Optional[_ItemFeedCursor],
        deadline: Optional[float],
    ) -> PreparedPageRequest:
        """Build the request for one query page, with the query, its scope and search limits.

        :param str or None token: The continuation token for the next page, or None.
        :param _ItemFeedCursor or None cursor: The cursor created by this page iterator.
        :param float or None deadline: The time (monotonic clock) by which the page fetch must finish.
        :return: The request for the page.
        :rtype: ~azure.cosmos._backend.contracts.PreparedPageRequest
        """
        prepared = super().prepared(token, cursor, deadline)
        return replace(
            prepared,
            op=OP_QUERY_ITEMS,
            query=self.query,
            parameters=self.parameters,
            query_body=self.query_body,
            query_scope=self.scope,
            partition_key=self.partition_key,
            settings=replace(
                prepared.settings,
                query=replace(
                    prepared.settings.query,
                    vector_search_max_items=self.vector_search_max_items,
                    full_text_score_scope=self.full_text_score_scope,
                    hybrid_search_max_items=self.hybrid_search_max_items,
                ),
            ),
        )


class QueryPageState(FeedPageState):
    """Track a query iterator's position and last delivered continuation token.

    Empty responses can advance the cursor without delivering rows. Publish a
    new continuation token only after the response hook succeeds and the page
    is ready to return.
    """

    config: QueryConfig
    PAGER_NAME = "query"
    FAILED_MESSAGE = "Query pager failed; start a new query with the last delivered continuation token."

    def __init__(self, config: QueryConfig, headers: CaseInsensitiveDict, token: Optional[str]) -> None:
        validate_query_continuation(token)
        super().__init__(config, headers, token)
        self.more = True
        self.resumable = True
        self.response_pending = False
        self.last_delivered_continuation_token = token

    def capture(self, headers: Any, body: Any) -> None:
        """Decode the index metrics and query advice headers, then record the response.

        :param Any headers: The response headers.
        :param Any body: The response body.
        :return: None.
        :rtype: None
        """
        headers = CaseInsensitiveDict(headers)
        for name, decode in (
            (
                http_constants.HttpHeaders.IndexUtilization,
                _utils.get_index_metrics_info,
            ),
            (http_constants.HttpHeaders.QueryAdvice, get_query_advice_info),
        ):
            if headers.get(name) is not None:
                headers[name] = decode(headers[name])
        super().capture(headers, body)
        self.response_pending = True

    def parse(self, page: BackendPage) -> list[Any]:
        """Turn one query page into rows and save whether more pages follow.

        :param BackendPage page: The page response to parse.
        :return: The rows of the page.
        :rtype: list[Any]
        :raises RuntimeError: The page does not say whether more pages follow.
        """
        self.response_pending = False
        if page.has_more is None:
            raise RuntimeError("The query response did not indicate whether more pages are available.")
        self.more = page.has_more
        self.resumable = self.resumable and page.continuation_supported
        headers = CaseInsensitiveDict(page.headers or {})
        token = page.continuation
        if token is None:
            headers.pop("x-ms-continuation", None)
        else:
            headers["x-ms-continuation"] = token
        return super().parse(replace(page, continuation=token, headers=headers))

    def is_done(self) -> bool:
        return not self.more

    def accept(self, rows: list[Any], deadline: Optional[float]) -> list[Any]:
        """Deliver the rows and save the token of this page as the last delivered one.

        :param list[Any] rows: The rows being delivered.
        :param float or None deadline: The time (monotonic clock) by which the fetch must finish.
        :return: The rows.
        :rtype: list[Any]
        """
        self.finish(rows, deadline, notify_hook=False)
        self.last_delivered_continuation_token = self.token
        if self.config.response_state is not None and self.responses:
            self.config.response_state.last_response_headers = deepcopy(self.headers)
        return rows

    def finish_response(
        self, rows: list[Any], previous: Optional[str], deadline: Optional[float]
    ) -> Optional[list[Any]]:
        """Call the response hook for this response, then deliver the rows if they are ready.

        :param list[Any] rows: The rows of the page just fetched.
        :param str or None previous: The continuation token before this fetch.
        :param float or None deadline: The time (monotonic clock) by which the fetch must finish.
        :return: The rows to deliver, or None when the page was empty and another fetch is needed.
        :rtype: list[Any] or None
        """
        deliver = self.should_deliver(rows, previous)
        remaining_timeout(deadline)
        if self.response_pending:
            self.notify_response(self.captured, self.envelope)
            self.response_pending = False
        return self.accept(rows, deadline) if deliver else None

    def invalidate(self, error: BaseException) -> None:
        """Attach the last delivered token to an AzureError without a token, then update iterator state.

        :param BaseException error: The error raised while fetching a page.
        """
        if isinstance(error, AzureError) and not error.continuation_token:
            error.continuation_token = self.last_delivered_continuation_token
        super().invalidate(error)

    def should_deliver(self, rows: list[Any], previous: Optional[str]) -> bool:
        """Return True when the page has rows or the query has ended.

        :param list[Any] rows: The rows of the page just fetched.
        :param str or None previous: The continuation token before this fetch.
        :return: Whether to deliver the rows now.
        :rtype: bool
        :raises RuntimeError: A resumable query has more results, but an empty page
            returned the same continuation token.
        """
        if rows or not self.more:
            return True
        if self.resumable and previous == self.token:
            raise RuntimeError("Query returned an empty page without continuation progress.")
        return False


@trace_operation(
    binding_operation="query_items",
    operation_name="query_items",
    name_of_span="ContainerProxy.query_items.fetch",
)
def _fetch_rust_page(
    config: QueryConfig,
    state: QueryPageState,
    deadline: Optional[float],
    **_tracing_kwargs: Any,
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
    pages = config.backend.execute_pages(
        config.prepared(state.token, state.cursor, deadline),
        deadline=deadline,
    )
    try:
        page = next(pages)
    except StopIteration as error:
        raise RuntimeError("The query ended before the expected page was returned.") from error
    finally:
        pages.close()
    rows = state.parse(page)
    return state.finish_response(rows, previous, deadline)


class QueryPageIterator(Iterator[Iterator[Any]]):
    """Yield query pages until the response reports no more results.

    A missing continuation token does not by itself end the query.
    """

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
        """Return the continuation token of the last delivered page.

        :return: The token, or None when no page has been delivered and the call had no token.
        :rtype: str or None
        :raises ValueError: This query cannot be resumed from a token.
        """
        if not self.state.resumable:
            raise ValueError(
                "This query cannot be resumed from a continuation token; continue using this iterator."
            )
        return self.state.last_delivered_continuation_token

    def __next__(self) -> Any:
        state = self.state
        if state.done:
            raise StopIteration
        state.acquire_fetch_lock()
        try:
            deadline = state.config.deadline()
            state.begin()
            while True:
                rows = _fetch_rust_page(
                    state.config,
                    state,
                    deadline,
                    **state.config.recording_options.kwargs,
                )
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

    next = __next__


def query_items(proxy: Any, kwargs: dict[str, Any]) -> CosmosItemPaged:
    """Check the query inputs and return a pager; pages are fetched during iteration.

    :param Any proxy: The container proxy to query.
    :param dict[str, Any] kwargs: The caller's query_items keywords.
    :return: A pager over the query results.
    :rtype: ~azure.cosmos.CosmosItemPaged
    """
    config = QueryConfig(proxy, kwargs)
    headers = CaseInsensitiveDict()
    return CosmosItemPaged(config, headers, page_iterator_class=QueryPageIterator, response_headers=headers)
