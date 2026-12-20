# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Metadata feeds use service continuation tokens, independently for each iterator."""
from copy import deepcopy
from contextlib import contextmanager
from dataclasses import replace
import math
import time

from azure.core.async_paging import AsyncList
from azure.core.tracing.decorator import distributed_trace
from azure.core.tracing.decorator_async import distributed_trace_async
from azure.core.utils import CaseInsensitiveDict

from .._backend._resource_request import (
    finish, prepare, resource_options, ResourceContext,
)
from .._cosmos_responses import CosmosAsyncItemPaged, CosmosItemPaged
from .._diagnostic_logging import PageLogging
from ._feed_request import _query_body


class MetadataPages:
    def __init__(self, config, continuation_token=None):
        self.config = config
        self.continuation_token = (config.prepared.settings.query.continuation
                                   if continuation_token is None else continuation_token)
        self._next_token = self.continuation_token
        self.done = False
        self.failed = False
        self.page_charge = None

    @contextmanager
    def fetching(self):
        if self.failed:
            raise RuntimeError("The page iterator failed; start a new iterator to resume.")
        self.failed = True
        self.page_charge = None
        self._pending_headers = None
        deadline = self.config.deadline
        if self.config.page_timeout is not None:
            deadline = time.monotonic() + self.config.page_timeout
        with self.config.logging.fetch():
            yield deadline
            if self._pending_headers is not None:
                self.config.headers.clear()
                self.config.headers.update(self._pending_headers)
                self.continuation_token = self._next_token
        self.failed = False

    def arguments(self, deadline):
        cfg = self.config
        prepared = cfg.prepared
        query = replace(prepared.settings.query, continuation=self._next_token)
        prepared = replace(prepared, settings=replace(prepared.settings, query=query))
        context = ResourceContext(cfg.connection, prepared.op)
        return cfg.connection, prepared, deadline, context

    def consume(self, raw, args):
        cfg = self.config
        _, prepared, deadline, context = args
        body = finish(raw, prepared, deadline, context)
        rows = body.get(cfg.key)
        if not isinstance(rows, list) or (
            prepared.op.startswith("list_") and not all(isinstance(row, dict) for row in rows)
        ):
            raise ValueError(f"{prepared.op} received an invalid {cfg.key} response.")
        headers = body.get_response_headers()
        token = headers.get("x-ms-continuation")
        if token and not rows and token == self._next_token:
            raise RuntimeError(f"{prepared.op} returned an empty page without continuation progress.")
        # One page can take several requests when the service returns empty pages first,
        # so the page's charge is the total for all of them.
        if "x-ms-request-charge" in headers:
            self.page_charge = (self.page_charge or 0) + float(headers["x-ms-request-charge"])
            if not math.isfinite(self.page_charge):
                raise ValueError("The service returned a non-finite request charge.")
        self._next_token = token
        self.done = not token
        if rows or self.done:
            self._pending_headers = headers
            if self.page_charge is not None:
                self._pending_headers["x-ms-request-charge"] = str(self.page_charge)
        return rows

    def __iter__(self):
        return self

    def __next__(self):
        with self.fetching() as deadline:
            while not self.done:
                rows = _FETCH[self.config.prepared.op](self, deadline, **self.config.tracing)
                if rows:
                    return iter(rows)
        raise StopIteration

    def __aiter__(self):
        return self

    async def __anext__(self):
        with self.fetching() as deadline:
            while not self.done:
                rows = await _FETCH_ASYNC[self.config.prepared.op](self, deadline, **self.config.tracing)
                if rows:
                    return AsyncList(rows)
        raise StopAsyncIteration


def _fetch(pages, deadline, **_tracing_options):
    args = pages.arguments(deadline)
    return pages.consume(pages.config.connection.item_client._send_raw(*args), args)  # pylint: disable=protected-access


async def _fetch_async(pages, deadline, **_tracing_options):
    args = pages.arguments(deadline)
    raw = await pages.config.connection.item_client._send_raw_async(*args, enforce_timeout=True)  # pylint: disable=protected-access
    return pages.consume(raw, args)


_OPS = {f"{verb}_{kind}": f"{owner}.{verb}_{kind}.fetch" for verb in ("list", "query")
        for kind, owner in (("databases", "CosmosClient"), ("containers", "DatabaseProxy"))}
_FETCH = {op: distributed_trace(name_of_span=span)(_fetch) for op, span in _OPS.items()}
_FETCH_ASYNC = {op: distributed_trace_async(name_of_span=span)(_fetch_async)
                for op, span in _OPS.items()}


class MetadataFeed:
    def __init__(self, connection, op, link, query, kwargs, asynchronous, parameters):
        options = resource_options(kwargs, feed_operation=op)
        if query is None and op.startswith("query_"):
            if parameters is not None:
                raise ValueError("Query parameters require a query.")
            op = "list_" + op.removeprefix("query_")
        self.connection = connection
        self.logging = PageLogging()
        scope = kwargs.get("timeout_scope", options.get("timeoutScope", "page"))
        self.key = "Databases" if op.endswith("databases") else "DocumentCollections"
        body = None if query is None else _query_body(query, parameters, op)
        self.tracing = {key: deepcopy(kwargs[key]) if key.startswith("tracing_") else kwargs[key]
                        for key in ("tracing_attributes", "tracing_options")
                        if key in kwargs}
        self.prepared, self.deadline, _ = prepare(connection, op, link, body, deepcopy(options), kwargs)
        self.page_timeout = self.prepared.settings.timeout_seconds if scope == "page" else None
        self.headers = CaseInsensitiveDict()
        pager_class = CosmosAsyncItemPaged if asynchronous else CosmosItemPaged
        self.pager = pager_class(self, page_iterator_class=MetadataPages, response_headers=self.headers)


def resource_pager(connection, op, link, query, kwargs, *, asynchronous=False, parameters=None):
    return MetadataFeed(connection, op, link, query, kwargs, asynchronous, parameters).pager
