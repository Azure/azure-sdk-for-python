# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""List or query containers. Options are checked before iteration; pages are fetched on demand."""

from __future__ import annotations

import time
from copy import deepcopy
from dataclasses import replace
from typing import Any, Mapping, Optional

from azure.core.paging import ItemPaged

from .. import _base, http_constants
from .._backend.contracts import PreparedPageRequest
from .._constants import _Constants, TimeoutScope
from .._operation_deadline import remaining_timeout
from .._metadata_feed_requests import (
    build_list_containers_page,
    build_query_containers_page,
    is_list_containers_supported,
    is_query_containers_supported,
)
from ._client_context import require_client_context
from ._metadata_feed import MetadataFeedPageIterator, MetadataFeedTiming, RecordingOptions
from ._request_settings import (
    compose_item_options,
    validate_operation_timeout,
    normalize_metadata_page_size,
    normalize_query_specification,
    reject_unknown_feed_kwargs,
)
from ._response_parse import validate_response_hook_is_synchronous


class ListContainersConfig(MetadataFeedTiming):  # pylint: disable=too-many-instance-attributes
    """The settings of one list_containers call.

    :param proxy: The DatabaseProxy that owns the listing.
    :param dict[str, Any] kwargs: The call keywords. Used keywords are removed from this dict.
    :raises TypeError: The response hook is not callable or is async, or an option is not supported.
    :raises ValueError: The timeout or page size is not valid.
    """

    operation = "list_containers"
    response_key = "DocumentCollections"
    owner_name = "DatabaseProxy"

    def __init__(self, proxy: Any, kwargs: dict[str, Any]) -> None:
        started = time.monotonic()
        self.hook = kwargs.pop("response_hook", None)
        if self.hook is not None and not callable(self.hook):
            raise TypeError(f"{self.operation} response_hook must be callable or None.")
        validate_response_hook_is_synchronous(self.hook, self.operation)
        for options in (kwargs.get("request_options"), kwargs.get("feed_options")):
            if not isinstance(options, Mapping):
                continue
            for name, key in (
                ("session_token", "sessionToken"),
                ("populate_query_metrics", "populateQueryMetrics"),
                ("no_response", "responsePayloadOnWriteDisabled"),
            ):
                if name in options or key in options:
                    raise TypeError(f"{self.operation}() does not support the '{name}' option")
        self.options = deepcopy(compose_item_options(kwargs))
        if "no_response" in kwargs or "responsePayloadOnWriteDisabled" in self.options:
            raise TypeError(f"{self.operation}() does not support the 'no_response' option")
        kwargs.pop("timeout", None)
        self.options.pop(_Constants.OperationStartTime, None)
        self.kwargs = kwargs
        self.recording_options = RecordingOptions.snapshot(kwargs)
        timeout = self.options.get("timeout")
        validate_operation_timeout(timeout, self.operation)
        super().__init__(timeout, self.options.get(_Constants.TimeoutScope) == TimeoutScope.OPERATION, started)
        self.telemetry_owner = proxy
        context = require_client_context(proxy._client_context)
        self.adapter = context.adapter
        self.response_state = context.response_state
        self.default_headers = dict(context.default_headers)
        normalize_metadata_page_size(self.options, self.default_headers, operation=self.operation)
        self.path = _base.GetPathFromLink(proxy.database_link, http_constants.ResourceType.Collection)
        self.check_options(self._page_query_payload())

    @property
    def query_payload(self) -> Optional[dict[str, Any]]:
        return None

    @property
    def binding_operation(self) -> str:
        return "list_containers" if self.query_payload is None else "query_containers"

    def _page_query_payload(self) -> Optional[dict[str, Any]]:
        """Return the query body to send with the next page, or None for a plain listing.

        :return: The query body, or None.
        :rtype: dict[str, Any] or None
        """
        return self.query_payload

    def bind_pager(self, pager: Any) -> None:
        """Pass the pager to the response hook as its second argument.

        :param pager: The ItemPaged or AsyncItemPaged object returned to the caller.
        :type pager: ItemPaged or AsyncItemPaged
        """
        hook = self.hook
        if hook is not None:
            self.hook = lambda headers: hook(headers, pager)

    def check_options(self, query: Optional[dict[str, Any]]) -> None:
        """Reject unsupported keywords and options.

        Runs when the listing is created, so mistakes are reported by the call
        itself, and again before each page.

        :param query: The query body for the page, or None for a plain listing.
        :type query: dict[str, Any] or None
        :return: None.
        :rtype: None
        :raises TypeError: An option is not supported.
        """
        eligible = (
            is_list_containers_supported(
                path=self.path,
                options=self.options,
                kwargs=self.kwargs,
                is_query_plan=False,
                resource_type=http_constants.ResourceType.Collection,
            )
            if query is None
            else is_query_containers_supported(
                path=self.path,
                query_payload=query,
                options=self.options,
                kwargs=self.kwargs,
                is_query_plan=False,
                resource_type=http_constants.ResourceType.Collection,
            )
        )
        if not eligible:
            remaining_kwargs = (
                self.kwargs.keys() - self.recording_options.kwargs.keys() - {_Constants.OperationStartTime}
            )
            reject_unknown_feed_kwargs(self.operation, remaining_kwargs)
            detail = f": {', '.join(repr(name) for name in sorted(remaining_kwargs))}" if remaining_kwargs else ""
            raise TypeError(f"{self.operation}() does not support these options{detail}.")

    def prepared(self, token: Optional[str], deadline: Optional[float]) -> PreparedPageRequest:
        """Build the request for one page.

        :param str or None token: Continuation token for the page, or None for the first page.
        :param float or None deadline: End time for this page.
        :return: The page request.
        :rtype: PreparedPageRequest
        :raises TypeError: An option is not supported.
        """
        query = self._page_query_payload()
        self.check_options(query)
        options = dict(self.options)
        options["continuation"] = token
        prepared = (
            build_list_containers_page(
                path=self.path,
                options=options,
                req_headers=self.default_headers,
            )
            if query is None
            else build_query_containers_page(
                path=self.path,
                query_payload=query,
                options=options,
                req_headers=self.default_headers,
            )
        )
        return replace(
            prepared,
            settings=replace(prepared.settings, timeout_seconds=remaining_timeout(deadline)),
        )


class QueryContainersConfig(ListContainersConfig):
    """The settings of one query_containers call.

    The query is checked and saved when the listing is created, as for
    query_databases. Later changes to the caller's query or parameters are not sent.

    :param proxy: The DatabaseProxy that owns the listing.
    :param query: The query text, or a dict with "query" and optional "parameters".
    :param parameters: Optional query parameters.
    :param dict[str, Any] kwargs: The call keywords. Used keywords are removed from this dict.
    """

    operation = "query_containers"

    def __init__(self, proxy: Any, query: Any, parameters: Any, kwargs: dict[str, Any]) -> None:
        for options in (kwargs.get("request_options"), kwargs.get("feed_options")):
            if isinstance(options, Mapping) and (
                "enable_cross_partition_query" in options or "enableCrossPartitionQuery" in options
            ):
                raise TypeError(f"{self.operation}() does not support the 'enable_cross_partition_query' option")
            if isinstance(options, Mapping) and ("content_type" in options or "contentType" in options):
                raise TypeError(f"{self.operation}() does not support the 'content_type' option")
        if "content_type" in kwargs:
            raise TypeError(f"{self.operation}() does not support the 'content_type' option")
        self._query: Optional[dict[str, Any]] = None
        if query is None and parameters is not None:
            raise ValueError(
                f"{self.operation}() received parameters but no query. "
                "Pass the SQL query with the parameters, or call list_containers() to get every container."
            )
        if query is not None:
            if query is not None and not isinstance(query, (str, dict)):
                raise TypeError("query body must be a dict or string.")
            text, values = normalize_query_specification(query, parameters, operation=self.operation)
            self._query = {"query": text, "parameters": list(values)}
        super().__init__(proxy, kwargs)

    @property
    def query_payload(self) -> Optional[dict[str, Any]]:
        return self._query


def list_containers(proxy: Any, kwargs: dict[str, Any]) -> ItemPaged[dict[str, Any]]:
    """Return a pager over every container in the database.

    :param proxy: The DatabaseProxy.
    :type proxy: ~azure.cosmos.DatabaseProxy
    :param dict[str, Any] kwargs: The call keywords.
    :return: The containers as dicts.
    :rtype: ItemPaged[dict[str, Any]]
    """
    config = ListContainersConfig(proxy, kwargs)
    pager: ItemPaged[dict[str, Any]] = ItemPaged(config, page_iterator_class=MetadataFeedPageIterator)
    config.bind_pager(pager)
    return pager


def query_containers(proxy: Any, query: Any, parameters: Any, kwargs: dict[str, Any]) -> ItemPaged[Any]:
    """Return a pager over the results of a query on the database's containers.

    :param proxy: The DatabaseProxy.
    :type proxy: ~azure.cosmos.DatabaseProxy
    :param query: The query text, or a dict with "query" and optional "parameters".
    :type query: str or dict
    :param parameters: Optional query parameters.
    :type parameters: list[dict[str, Any]] or None
    :param dict[str, Any] kwargs: The call keywords.
    :return: The query results.
    :rtype: ItemPaged[Any]
    """
    config = QueryContainersConfig(proxy, query, parameters, kwargs)
    pager: ItemPaged[Any] = ItemPaged(config, page_iterator_class=MetadataFeedPageIterator)
    config.bind_pager(pager)
    return pager
