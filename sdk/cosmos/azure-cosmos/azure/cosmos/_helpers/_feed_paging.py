# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Manage the cursor, timeout and response headers for one page iterator."""
from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass, field
import inspect
import json
import math
from threading import Lock
import time

from azure.core.exceptions import AzureError
from azure.core.tracing.decorator import distributed_trace
from azure.core.utils import CaseInsensitiveDict

from .. import _utils
from .._backend.item_client import _remaining
from .._cosmos_responses import CosmosDict, CosmosItemPaged
from .._query_advisor import get_query_advice_info
from .._response_decoding import decode_response_body
from ..exceptions import CosmosClientTimeoutError
from ..http_constants import HttpHeaders
from ._feed_request import FeedConfig, validate_token


@dataclass
class _PageResponses:
    headers: CaseInsensitiveDict = field(default_factory=CaseInsensitiveDict)
    charge: float | None = None
    last_body: dict | None = None


class FeedPageState:
    def __init__(self, config, headers, token):
        validate_token(config.operation, token)
        self.config = config
        self.headers = headers
        self.token = self.delivered = token
        self.resumable = True
        self.cursor = None
        self.failed = self.done = False
        self.lock = Lock()
        self.page = _PageResponses()

    @property
    def is_query(self):
        return self.config.operation == "query_items"

    def ensure_cursor(self, binding):
        if self.cursor is None:
            cursor = binding._ItemFeedCursor()  # pylint: disable=protected-access
            if not hasattr(cursor, "can_retry_setup"):
                raise RuntimeError("The installed azure-cosmos package is missing a component needed to read "
                                   "item pages. Reinstall the package and try again.")
            self.cursor = cursor
        return self.cursor

    def failed_message(self):
        if self.is_query:
            return ("Query pager failed. Run the same query again. If you saved a continuation token "
                    "after processing a page, resume from that token. Otherwise, restart from the beginning.")
        return "read_all_items pager failed; call read_all_items again to start from the beginning."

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
        if self.failed:
            raise RuntimeError(self.failed_message())
        if not self.lock.acquire(blocking=False):
            raise RuntimeError(f"Concurrent use of a {self.config.operation} pager is not supported.")
        try:
            self.page = _PageResponses()
            yield None if self.config.timeout is None else time.monotonic() + self.config.timeout
        except BaseException as error:
            if self.is_query and isinstance(error, AzureError) and not error.continuation_token:
                error.continuation_token = self.delivered
            if not (isinstance(error, AzureError) and not isinstance(error, CosmosClientTimeoutError)
                    and self.cursor is not None and self.cursor.can_retry_setup):
                self.failed = True
                self.cursor = None
            raise
        finally:
            self.lock.release()

    @property
    def continuation_token(self):
        if not self.is_query or not self.resumable:
            name = "This query" if self.is_query else "read_all_items"
            raise ValueError(f"{name} cannot be resumed from a continuation token; continue using this iterator.")
        return self.delivered

    def notify(self, headers, body):
        if self.config.hook is None:
            return
        try:
            result = self.config.hook(deepcopy(headers), CosmosDict(deepcopy(body), response_headers=deepcopy(headers)))
        except (StopIteration, StopAsyncIteration) as error:
            raise RuntimeError(f"{self.config.operation} response_hook raised an iteration-stop exception.") from error
        if inspect.iscoroutine(result):
            result.close()
        if inspect.isawaitable(result) or inspect.isasyncgen(result):
            raise TypeError(f"{self.config.operation} response_hook must be synchronous.")

    def capture(self, headers, body):
        if self.is_query:
            for name, decode in ((HttpHeaders.IndexUtilization, _utils.get_index_metrics_info),
                                 (HttpHeaders.QueryAdvice, get_query_advice_info)):
                if name in headers:
                    headers[name] = decode(headers[name])
        self.config.connection.last_response_headers = deepcopy(headers)
        self.page.headers.update(headers)
        self.page.last_body = body
        if "x-ms-request-charge" in headers:
            self.page.charge = (self.page.charge or 0) + float(headers["x-ms-request-charge"])
            if not math.isfinite(self.page.charge):
                raise ValueError("The service returned a non-finite request charge.")
            self.page.headers["x-ms-request-charge"] = str(self.page.charge)
        if self.is_query:
            self.notify(headers, body)

    def consume(self, response, deadline):
        previous = self.token
        headers = response.headers
        more = self.cursor.has_more
        token = headers.get("x-ms-continuation")
        if not isinstance(more, bool) or (not self.is_query and token is not None):
            raise RuntimeError(f"The {self.config.operation} response contained invalid paging information.")
        if self.is_query:
            self.resumable = self.resumable and self.cursor.continuation_supported
        body = json.loads(decode_response_body(response.body(), operation_context=self.config.operation))
        rows = body.get("Documents") if isinstance(body, dict) else None
        if not isinstance(rows, list):
            raise ValueError(f"{self.config.operation} received an invalid Documents response envelope.")
        if not self.is_query and any(not isinstance(row, dict) for row in rows):
            raise ValueError("read_all_items received a non-object document.")
        self.token = token
        if self.is_query and not rows and more and self.resumable and token == previous:
            raise RuntimeError("Query returned an empty page without continuation progress.")
        _remaining(deadline)
        # A cursor may finish without another service response.
        if rows or headers:
            self.capture(headers, body)
        if not rows and more:
            return None
        _remaining(deadline)
        final = self.page.headers if self.page.last_body is not None else self.headers.copy()
        if token is None:
            final.pop("x-ms-continuation", None)
        if not self.is_query and self.page.last_body is not None:
            envelope = dict(self.page.last_body, Documents=rows)
            if "_count" in envelope:
                envelope["_count"] = len(rows)
            self.notify(final, envelope)
        self.headers.clear()
        self.headers.update(final)
        if self.page.last_body is not None:
            self.config.connection.last_response_headers = deepcopy(final)
        self.delivered = token
        self.done = not more
        if self.done:
            self.cursor = None
        return rows


def _fetch(state, deadline, **_tracing_options):
    response = state.config.client.fetch_feed_page(state, deadline)
    return state.consume(response, deadline)


_FETCH = {op: distributed_trace(name_of_span=f"ContainerProxy.{op}.fetch")(_fetch)
          for op in ("query_items", "read_all_items", "query_items_change_feed")}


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
        if state.done:
            raise StopIteration
        with state.fetching() as deadline:
            while True:
                rows = _FETCH[state.config.operation](state, deadline, **state.config.tracing)
                if rows is not None:
                    break
        if not rows:
            raise StopIteration
        return iter(rows)

    next = __next__


def feed_pager(proxy, kwargs, operation):
    config = FeedConfig(proxy, kwargs, operation)
    headers = CaseInsensitiveDict()
    return CosmosItemPaged(config, headers, page_iterator_class=FeedPageIterator, response_headers=headers)
