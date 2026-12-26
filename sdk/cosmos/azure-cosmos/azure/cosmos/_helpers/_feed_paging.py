# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Manage the cursor, timeout and response headers for one page iterator."""
from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass, field
from threading import Lock
import time

from azure.core.exceptions import AzureError, DecodeError
from azure.core.tracing.decorator import distributed_trace
from azure.core.utils import CaseInsensitiveDict

from .. import _utils
from .._backend.item_client import _remaining
from .._cosmos_responses import CosmosItemPaged, _RequestCharge
from .._query_advisor import get_query_advice_info
from ..exceptions import CosmosClientTimeoutError
from ..http_constants import HttpHeaders
from ._feed_request import FeedConfig, validate_token


@dataclass
class _PageResponses:
    headers: CaseInsensitiveDict = field(default_factory=CaseInsensitiveDict)
    charge: _RequestCharge = field(default_factory=_RequestCharge)
    last_body: dict | None = None


@contextmanager
def _holding(lock, busy_message):
    if not lock.acquire(blocking=False):
        raise RuntimeError(busy_message)
    try:
        yield
    finally:
        lock.release()


def _snapshot_headers(headers):
    snapshot = headers.copy()
    # Unlike wire header strings, decoded index metrics can contain nested lists and dictionaries.
    if HttpHeaders.IndexUtilization in snapshot:
        snapshot[HttpHeaders.IndexUtilization] = deepcopy(snapshot[HttpHeaders.IndexUtilization])
    return snapshot


class QueryHeaders(CaseInsensitiveDict):
    # Several independent by_page() iterators can publish to one pager.
    owner: object | None = None


class FeedPageState:  # pylint: disable=too-many-instance-attributes
    def __init__(self, config, headers, token):
        if config.operation == "query_items":
            validate_token(token)
        self.config = config
        self.headers = headers
        self.token = self.delivered = token
        self.iterator_id = object()
        self.bookmark_pending = False
        self.last_service_token = token
        self.cursor = None
        self.failed = self.done = False
        self.lock = Lock()
        self.page = _PageResponses()

    @property
    def is_query(self):
        return self.config.operation == "query_items"

    def ensure_cursor(self, extension):
        if self.cursor is None:
            cursor = extension._ItemFeedCursor()  # pylint: disable=protected-access
            if not hasattr(cursor, "can_retry_setup") or (self.is_query and not hasattr(cursor, "query_continuation")):
                raise RuntimeError("The installed azure-cosmos package is missing a component needed to read "
                                   "item pages. Reinstall the package and try again.")
            self.cursor = cursor
        return self.cursor

    def failed_message(self):
        return ("Query pager failed. Run the same query again. If you saved a continuation token "
                "after processing a page, resume from that token. Otherwise, restart from the beginning.")

    def page_request(self):
        """Build the arguments used to fetch the next page.

        :return: The prepared feed request and its continuation token, or None for a new feed.
        :rtype: tuple[PreparedFeed, str or None]
        """
        return self.config.prepared, self.token

    def accepts(self, status_code):
        return 200 <= status_code < 300

    @contextmanager
    def fetching(self):
        with _holding(self.lock, f"Concurrent use of a {self.config.operation} pager is not supported."):
            if self.failed:
                raise RuntimeError(self.failed_message())
            if self.done:
                # Let the iterator signal exhaustion without recording a fetch or a failure.
                yield None
                return
            try:
                self.page = _PageResponses()
                with self.config.logging.fetch():
                    yield None if self.config.timeout is None else time.monotonic() + self.config.timeout
            except BaseException as error:
                if (isinstance(error, AzureError) and not error.continuation_token
                        and (self.is_query or isinstance(error, DecodeError))):
                    error.continuation_token = self.delivered
                if not (isinstance(error, AzureError) and not isinstance(error, CosmosClientTimeoutError)
                        and self.cursor is not None and self.cursor.can_retry_setup):
                    self.failed = True
                    self.cursor = None
                raise

    @property
    def continuation_token(self):
        if not self.bookmark_pending or self.failed:
            return self.delivered
        with _holding(self.lock, "Cannot save a continuation during a page fetch."):
            # A fetch may have finished or failed before we acquired the lock.
            if not self.bookmark_pending or self.failed:
                return self.delivered
            self.delivered = self.cursor.query_continuation()
            self.bookmark_pending = False
            if self.delivered is not None and self.headers.owner is self.iterator_id:
                self.headers["x-ms-continuation"] = self.delivered
            return self.delivered

    def capture(self, headers, body):
        if self.is_query:
            for name, decode in ((HttpHeaders.IndexUtilization, _utils.get_index_metrics_info),
                                 (HttpHeaders.QueryAdvice, get_query_advice_info)):
                if name in headers:
                    headers[name] = decode(headers[name])
        self.config.connection.last_response_headers = _snapshot_headers(headers)
        self.page.headers.update(headers)
        self.page.last_body = body
        self.page.charge.add(headers)
        self.page.charge.apply(self.page.headers)

    def consume(self, response, deadline):
        headers = response.headers
        more = self.cursor.has_more
        token = headers.get("x-ms-continuation")
        if not isinstance(more, bool):
            raise RuntimeError(f"The {self.config.operation} response contained invalid paging information.")
        body = response.json()
        rows = body.get("Documents") if isinstance(body, dict) else None
        if not isinstance(rows, list):
            raise ValueError(f"{self.config.operation} received an invalid Documents response envelope.")
        # Only a fresh cursor takes a resume token. The retained plan advances itself.
        self.token = None
        if not rows and more and token is not None and token == self.last_service_token:
            raise RuntimeError("Query returned an empty page without continuation progress.")
        self.last_service_token = token
        _remaining(deadline)
        # A cursor may finish without another service response.
        if rows or headers or more or response.request_count is not None:
            self.capture(headers, body)
        if not rows and more:
            return None
        _remaining(deadline)
        if self.page.last_body is not None:
            final = self.page.headers
            if token is None:
                final.pop("x-ms-continuation", None)
            self.headers.clear()
            self.headers.update(final)
            self.headers.owner = self.iterator_id
            self.config.connection.last_response_headers = _snapshot_headers(final)
        elif self.headers.owner is self.iterator_id:
            self.headers.pop("x-ms-continuation", None)
        self.bookmark_pending = more
        self.done = not more
        if self.done:
            self.delivered = None
            self.cursor = None
        return rows


def _fetch(state, deadline, **_tracing_options):
    response = state.config.client.fetch_feed_page(state, deadline)
    return state.consume(response, deadline)


_FETCH = {op: distributed_trace(name_of_span=f"ContainerProxy.{op}.fetch")(_fetch)
          for op in ("query_items", "query_items_change_feed")}


class FeedPageIterator:
    def __init__(self, config, headers, continuation_token=None):
        self.state = FeedPageState(config, headers, config.token if continuation_token is None else continuation_token)

    @property
    def continuation_token(self):
        return self.state.continuation_token

    def __iter__(self):
        return self

    def __next__(self):
        state = self.state
        with state.fetching() as deadline:
            if state.done:
                raise StopIteration
            while True:
                rows = _FETCH[state.config.operation](state, deadline, **state.config.tracing)
                if rows is not None:
                    break
        if not rows:
            raise StopIteration
        return iter(rows)

    next = __next__


def feed_pager(proxy, kwargs):
    config = FeedConfig(proxy, kwargs)
    headers = QueryHeaders()
    return CosmosItemPaged(config, headers, page_iterator_class=FeedPageIterator, response_headers=headers)
