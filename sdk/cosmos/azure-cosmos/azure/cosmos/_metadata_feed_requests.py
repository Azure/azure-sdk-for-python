# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Validate and prepare database and container page requests."""
from __future__ import annotations

from dataclasses import replace
import time
from typing import Any, Mapping, Optional, Union

from . import _base as base
from . import http_constants
from ._backend.operations import (
    OP_LIST_CONTAINERS,
    OP_LIST_DATABASES,
    OP_QUERY_CONTAINERS,
    OP_QUERY_DATABASES,
)
from ._backend.contracts import PreparedPageRequest
from ._backend.partition_key_input import BindingPartitionKey
from ._constants import _Constants as Constants
from .exceptions import CosmosClientTimeoutError
from ._helpers._request_settings import (
    is_supported_operation_timeout,
    overrides_driver_owned_header,
    prepare_service_request_settings,
)

# Keywords the SDK uses for logging, tracing and timing. They are not request
# options, so they are allowed. Any other keyword makes the check return False.
_FEED_ALLOWED_KWARGS = frozenset(
    {
        Constants.OperationStartTime,
        "logger",
        "logging_enable",
        "tracing_options",
        "tracing_attributes",
        Constants.Kwargs.TIMEOUT,
    }
)


def _feed_options_supported(
    *,
    options: Mapping[str, Any],
    kwargs: Mapping[str, Any],
    is_query_plan: bool,
    resource_type: str,
    expected_resource_type: str,
) -> bool:
    """Check the options shared by database and container listings and queries.

    A timeout keyword must match the timeout in the options. Query plans,
    change feeds, hedging, unknown keywords, and overrides of SDK-managed
    headers are not supported here.

    :keyword options: Request options to check.
    :paramtype options: Mapping[str, Any]
    :keyword kwargs: Additional request arguments to check.
    :paramtype kwargs: Mapping[str, Any]
    :keyword bool is_query_plan: Whether this is a query-plan request.
    :keyword str resource_type: Actual resource type.
    :keyword str expected_resource_type: Resource type the caller supports.
    :return: Whether the request passes the shared feed checks for the expected resource type.
    :rtype: bool
    """
    if is_query_plan or resource_type != expected_resource_type or options.get("changeFeedState") is not None:
        return False
    timeout = options.get(Constants.Kwargs.TIMEOUT)
    if not is_supported_operation_timeout(timeout):
        return False
    # The builder sends the option value. Do not accept a timeout supplied
    # only as a keyword, or one that differs from the option.
    if Constants.Kwargs.TIMEOUT in kwargs and kwargs[Constants.Kwargs.TIMEOUT] != timeout:
        return False
    return not (
        Constants.Kwargs.AVAILABILITY_STRATEGY in options
        or set(kwargs).difference(_FEED_ALLOWED_KWARGS)
        or overrides_driver_owned_header(options)
    )


def is_list_containers_supported(
    *,
    path: str,
    options: Mapping[str, Any],
    kwargs: Mapping[str, Any],
    is_query_plan: bool,
    resource_type: str,
) -> bool:
    """Check the database path and options for a list_containers page.

    :keyword str path: Container-feed path under a database.
    :keyword options: Listing options.
    :paramtype options: Mapping[str, Any]
    :keyword kwargs: Additional listing arguments.
    :paramtype kwargs: Mapping[str, Any]
    :keyword bool is_query_plan: Whether this is a query-plan request.
    :keyword str resource_type: Requested resource type.
    :return: Whether the path identifies a container feed and the request passes the shared feed checks.
    :rtype: bool
    """
    if not _database_link_from_colls_path(path):
        return False
    return _feed_options_supported(
        options=options,
        kwargs=kwargs,
        is_query_plan=is_query_plan,
        resource_type=resource_type,
        expected_resource_type=http_constants.ResourceType.Collection,
    )


def is_query_containers_supported(
    *,
    path: str,
    query_payload: Optional[Union[str, dict[str, Any]]],
    options: Mapping[str, Any],
    kwargs: Mapping[str, Any],
    is_query_plan: bool,
    resource_type: str,
) -> bool:
    """Check the query dictionary, database path, and container-page options.

    :keyword str path: Container-feed path under a database.
    :keyword query_payload: Query dictionary, plain-text query, or None.
    :paramtype query_payload: str or dict[str, Any] or None
    :keyword options: Query options.
    :paramtype options: Mapping[str, Any]
    :keyword kwargs: Additional query arguments.
    :paramtype kwargs: Mapping[str, Any]
    :keyword bool is_query_plan: Whether this is a query-plan request.
    :keyword str resource_type: Requested resource type.
    :return: Whether a query dictionary and container-feed path were supplied and the request passes the feed checks.
    :rtype: bool
    """
    # A plain-text query string is not supported here; only the query dictionary is.
    if not isinstance(query_payload, dict):
        return False
    if not _database_link_from_colls_path(path):
        return False
    return _feed_options_supported(
        options=options,
        kwargs=kwargs,
        is_query_plan=is_query_plan,
        resource_type=resource_type,
        expected_resource_type=http_constants.ResourceType.Collection,
    )


def is_list_databases_supported(
    *,
    options: Mapping[str, Any],
    kwargs: Mapping[str, Any],
    is_query_plan: bool,
    resource_type: str,
) -> bool:
    """Check whether the request can list a page of databases.

    :keyword options: Listing options.
    :paramtype options: Mapping[str, Any]
    :keyword kwargs: Additional listing arguments.
    :paramtype kwargs: Mapping[str, Any]
    :keyword bool is_query_plan: Whether this is a query-plan request.
    :keyword str resource_type: Requested resource type.
    :return: Whether the request passes the database feed checks.
    :rtype: bool
    """
    return _feed_options_supported(
        options=options,
        kwargs=kwargs,
        is_query_plan=is_query_plan,
        resource_type=resource_type,
        expected_resource_type=http_constants.ResourceType.Database,
    )


def is_query_databases_supported(
    *,
    query_payload: Optional[Union[str, dict[str, Any]]],
    options: Mapping[str, Any],
    kwargs: Mapping[str, Any],
    is_query_plan: bool,
    resource_type: str,
) -> bool:
    """Check the query dictionary and options for a query_databases page.

    :keyword query_payload: Query dictionary, plain-text query, or None.
    :paramtype query_payload: str or dict[str, Any] or None
    :keyword options: Query options.
    :paramtype options: Mapping[str, Any]
    :keyword kwargs: Additional query arguments.
    :paramtype kwargs: Mapping[str, Any]
    :keyword bool is_query_plan: Whether this is a query-plan request.
    :keyword str resource_type: Requested resource type.
    :return: Whether the query is a dictionary and the request passes the database feed checks.
    :rtype: bool
    """
    # A plain-text query string is not supported here; only the query dictionary is.
    if not isinstance(query_payload, dict):
        return False
    return _feed_options_supported(
        options=options,
        kwargs=kwargs,
        is_query_plan=is_query_plan,
        resource_type=resource_type,
        expected_resource_type=http_constants.ResourceType.Database,
    )


def _build_prepared_page_request(
    *,
    op: str,
    container_link: str,
    resource_type: str,
    options: Mapping[str, Any],
    req_headers: Mapping[str, Any],
    query_payload: Optional[Union[str, Mapping[str, Any]]] = None,
) -> PreparedPageRequest:
    """Build a prepared page request from client headers and request options.

    :keyword str op: Backend operation identifier.
    :keyword str container_link: Resource link, or an empty string for account-level feeds.
    :keyword str resource_type: Resource type used when preparing headers and settings.
    :keyword options: Request options, including paging and partition-key values.
    :paramtype options: Mapping[str, Any]
    :keyword req_headers: Request headers used as the initial header mapping.
    :paramtype req_headers: Mapping[str, Any]
    :keyword query_payload: SQL text or query dictionary; None for a read feed.
    :paramtype query_payload: str or Mapping[str, Any] or None
    :return: Prepared page request with dedicated paging, query, and partition-key fields.
    :rtype: ~azure.cosmos._backend.contracts.PreparedPageRequest
    :raises ~azure.cosmos.exceptions.CosmosClientTimeoutError: For a database or container
        feed, the operation time limit has already passed.
    :raises ValueError: The page-size header is not an integer.
    """
    if resource_type in ("dbs", "colls"):
        timeout = options.get(Constants.Kwargs.TIMEOUT)
        started = options.get(Constants.OperationStartTime)
        if timeout is not None and started is not None and time.time() - started >= timeout:
            raise CosmosClientTimeoutError()
    header_options = {key: value for key, value in options.items() if key not in ("maxItemCount", "continuation")}
    headers, settings = prepare_service_request_settings(header_options, req_headers, resource_type=resource_type)
    raw_count = headers.pop(http_constants.HttpHeaders.PageSize, None)
    max_item_count = options.get("maxItemCount")
    if max_item_count is None and raw_count is not None:
        try:
            max_item_count = int(raw_count)
        except ValueError as error:
            raise ValueError("x-ms-max-item-count must be an integer.") from error
    raw_continuation = headers.pop(http_constants.HttpHeaders.Continuation, None)
    continuation = options.get("continuation")
    if continuation is None:
        continuation = raw_continuation
    headers.pop(http_constants.HttpHeaders.PartitionKey, None)
    if query_payload is not None:
        headers.pop(http_constants.HttpHeaders.IsQuery, None)
        settings = replace(settings, query=replace(settings.query, is_query=True))
    return PreparedPageRequest(
        op=op,
        container_link=container_link,
        query=query_payload if isinstance(query_payload, str) else (
            query_payload.get("query") if query_payload is not None else None
        ),
        parameters=tuple(query_payload.get("parameters") or ()) if isinstance(query_payload, Mapping) else (),
        partition_key=BindingPartitionKey("cross_partition"),
        max_item_count=max_item_count,
        continuation=continuation,
        headers=headers,
        settings=settings,
    )


def build_list_databases_page(
    *,
    options: Mapping[str, Any],
    req_headers: Mapping[str, Any],
) -> PreparedPageRequest:
    """Build a prepared page request for listing databases, with no SQL query.

    :keyword options: Listing options, including an optional content type.
    :paramtype options: Mapping[str, Any]
    :keyword req_headers: Initial request headers.
    :paramtype req_headers: Mapping[str, Any]
    :return: Prepared database-listing page request.
    :rtype: ~azure.cosmos._backend.contracts.PreparedPageRequest
    """
    prepared = _build_prepared_page_request(
        op=OP_LIST_DATABASES,
        container_link="",
        resource_type="dbs",
        options=options,
        req_headers=req_headers,
    )
    if options.get("contentType"):
        prepared = replace(
            prepared,
            settings=replace(
                prepared.settings,
                resource=replace(prepared.settings.resource, content_type=options["contentType"]),
            ),
        )
    return prepared


def build_query_databases_page(
    *,
    query_payload: Union[str, Mapping[str, Any]],
    options: Mapping[str, Any],
    req_headers: Mapping[str, Any],
) -> PreparedPageRequest:
    """Build a prepared page request carrying the database query.

    :keyword query_payload: SQL text or query dictionary.
    :paramtype query_payload: str or Mapping[str, Any]
    :keyword options: Query and paging options.
    :paramtype options: Mapping[str, Any]
    :keyword req_headers: Initial request headers.
    :paramtype req_headers: Mapping[str, Any]
    :return: Prepared database-query page request.
    :rtype: ~azure.cosmos._backend.contracts.PreparedPageRequest
    """
    return _build_prepared_page_request(
        op=OP_QUERY_DATABASES,
        container_link="",
        resource_type="dbs",
        query_payload=query_payload,
        options=options,
        req_headers=req_headers,
    )


def _database_link_from_colls_path(path: str) -> str:
    """Turn "dbs/checkout/colls" into "dbs/checkout", or return "" for an invalid path.

    :param str path: Container-feed path, optionally surrounded by slashes.
    :return: Database resource link, or an empty string if the path does not match.
    :rtype: str
    """
    normalized_path = base.TrimBeginningAndEndingSlashes(path)
    if not normalized_path.endswith("/colls"):
        return ""
    database_link = normalized_path[: -len("/colls")]
    parts = database_link.split("/")
    if len(parts) != 2 or parts[0] != "dbs" or not parts[1]:
        return ""
    return database_link


def build_list_containers_page(
    *,
    path: str,
    options: Mapping[str, Any],
    req_headers: Mapping[str, Any],
) -> PreparedPageRequest:
    """Build a prepared page request for listing containers in the named database.

    :keyword str path: Container-feed path under the database.
    :keyword options: Listing and paging options.
    :paramtype options: Mapping[str, Any]
    :keyword req_headers: Initial request headers.
    :paramtype req_headers: Mapping[str, Any]
    :return: Prepared container-listing page request.
    :rtype: ~azure.cosmos._backend.contracts.PreparedPageRequest
    """
    return _build_prepared_page_request(
        op=OP_LIST_CONTAINERS,
        container_link=_database_link_from_colls_path(path),
        resource_type="colls",
        options=options,
        req_headers=req_headers,
    )


def build_query_containers_page(
    *,
    path: str,
    query_payload: Union[str, Mapping[str, Any]],
    options: Mapping[str, Any],
    req_headers: Mapping[str, Any],
) -> PreparedPageRequest:
    """Build a prepared page request carrying the container query and database link.

    :keyword str path: Container-feed path under the database.
    :keyword query_payload: SQL text or query dictionary.
    :paramtype query_payload: str or Mapping[str, Any]
    :keyword options: Query and paging options.
    :paramtype options: Mapping[str, Any]
    :keyword req_headers: Initial request headers.
    :paramtype req_headers: Mapping[str, Any]
    :return: Prepared container-query page request.
    :rtype: ~azure.cosmos._backend.contracts.PreparedPageRequest
    """
    return _build_prepared_page_request(
        op=OP_QUERY_CONTAINERS,
        container_link=_database_link_from_colls_path(path),
        resource_type="colls",
        query_payload=query_payload,
        options=options,
        req_headers=req_headers,
    )
