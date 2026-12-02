# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

"""Create, read, replace and delete containers. Each response hook receives
headers from its own request.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Callable, Mapping, Optional

from .._backend.capabilities import OperationRouting
from .._backend.contracts import BackendResponse, PreparedRequest
from .._backend.operations import (
    OP_CREATE_CONTAINER,
    OP_DELETE_CONTAINER,
    OP_READ_CONTAINER,
    OP_REPLACE_CONTAINER,
)
from .._backend.cosmos_backend import CosmosBackend
from .._cosmos_responses import CosmosDict
from ..exceptions import CosmosResourceNotFoundError
from ..http_constants import StatusCodes, SubStatusCodes
from .._operation_deadline import legacy_deadline_kwargs, legacy_deadline_options, remaining_timeout
from .._helpers._request_container import (
    build_create_container_prepared,
    build_delete_container_prepared,
    build_read_container_prepared,
    build_replace_container_prepared,
    container_change_routing,
)
from .._helpers._request_database import resource_request_options_error
from .._helpers._response_parse import (
    process_backend_response,
    process_create_response,
    process_delete_response,
    with_response_header_snapshot,
)
from .._helpers._wire_encoding import serialize_body_to_bytes


def container_creation_retry_delay(
    error: CosmosResourceNotFoundError, retry_count: int, deadline: Optional[float]
) -> Optional[float]:
    """Return how long to wait before reading a container again.

    ``create_container_if_not_exists`` uses this after its create failed because
    another caller created the container at the same time, and the read then
    returned 404 with sub-status 1013 (the container is still being created).
    Up to 9 more reads are allowed. The wait doubles from 0.1 seconds up to
    1 second and never goes past the deadline. If the deadline has already
    passed, ``CosmosClientTimeoutError`` is raised.

    :param error: Failure from reading the concurrently created container.
    :type error: ~azure.cosmos.exceptions.CosmosResourceNotFoundError
    :param int retry_count: Number of additional reads already attempted.
    :param float or None deadline: Original operation deadline, if supplied.
    :return: Delay in seconds, or None when the caller should raise the read error.
    :rtype: float or None
    """
    if (
        error.status_code != StatusCodes.NOT_FOUND
        or error.sub_status != SubStatusCodes.CONTAINER_CREATE_IN_PROGRESS
    ):
        return None
    remaining = remaining_timeout(deadline)
    if retry_count >= 9:
        return None
    delay = min(0.1 * 2 ** retry_count, 1.0)
    return min(delay, remaining) if remaining is not None else delay


class ContainerHelperBase:
    """State and shared steps of the sync and async container helpers."""

    def __init__(self, client_connection: Any, backend: Any) -> None:
        """Store the client connection and the backend that sends the requests.

        :param Any client_connection: The client's connection object.
        :param Any backend: The backend that sends the requests.
        """
        self._client_connection = client_connection
        self._backend = backend

    def _parse_response(self, response: BackendResponse) -> CosmosDict:
        """Turn a read or replace response into container properties and save its headers.

        :param BackendResponse response: The response returned by the backend.
        :return: Container properties with response headers.
        :rtype: ~azure.cosmos.CosmosDict
        """
        return process_backend_response(response, client_connection=self._client_connection)

    @staticmethod
    def _read_routing(
        routing: Optional[OperationRouting],
        request_options: Mapping[str, Any],
        operation_kwargs: Mapping[str, Any],
    ) -> OperationRouting:
        """Return the routing for a container read.

        The read is allowed only when the caller's routing (if given) and the
        read option check both allow it.

        :param OperationRouting or None routing: Routing from the caller, or None.
        :param Mapping[str, Any] request_options: Internal read options to check.
        :param Mapping[str, Any] operation_kwargs: Remaining call keywords to check.
        :return: The routing to use for the read.
        :rtype: ~azure.cosmos._backend.capabilities.OperationRouting
        """
        error = resource_request_options_error(request_options, operation_kwargs)
        if routing is None:
            routing = OperationRouting(OP_READ_CONTAINER)
        if error is None or not routing.supported:
            return routing
        method = routing.capability or "ContainerProxy.read"
        return replace(
            routing, supported=False, unsupported_message=routing.unsupported_message or f"{method}() {error}"
        )


class ContainerHelper(ContainerHelperBase):
    """Run container operations for the sync client."""

    _backend: CosmosBackend

    def create_container(
        self,
        database_link: Any,
        container_definition: Mapping[str, Any],
        request_options: Mapping[str, Any],
        *,
        response_hook: Optional[Callable[[Mapping[str, Any], CosmosDict], None]] = None,
        kwargs: Optional[Mapping[str, Any]] = None,
        deadline: Optional[float] = None,
        prepared: Optional[PreparedRequest] = None,
    ) -> CosmosDict:
        """Create a container and return its properties.

        :param Any database_link: Parent database resource link.
        :param Mapping[str, Any] container_definition: Container properties to create.
        :param Mapping[str, Any] request_options: Internal creation options.
        :keyword callable or None response_hook: Synchronous callback receiving copied headers and properties.
        :keyword Mapping[str, Any] or None kwargs: Remaining operation keywords forwarded to execution.
        :keyword float or None deadline: Monotonic deadline shared by preparation and execution.
        :keyword PreparedRequest or None prepared: Request built by preflight_create_container; only its
            body is rebuilt.
        :return: Created container properties with response headers.
        :rtype: ~azure.cosmos.CosmosDict
        """
        operation_kwargs = dict(kwargs or {})
        operation_kwargs.pop("response_hook", None)

        def build_request() -> PreparedRequest:
            if prepared is not None:
                # Looking up the global secondary index source changes only the body.
                return replace(prepared, body_bytes=serialize_body_to_bytes(container_definition))
            return build_create_container_prepared(
                database_link, container_definition, request_options, kwargs=operation_kwargs
            )

        remaining_timeout(deadline)
        result = self._backend.run_operation(
            build_request=build_request,
            routing=container_change_routing(OP_CREATE_CONTAINER, request_options, operation_kwargs),
            legacy_call=lambda: self._client_connection.CreateContainer(
                database_link=database_link,
                collection=container_definition,
                options=legacy_deadline_options(request_options, deadline),
                **legacy_deadline_kwargs(operation_kwargs, deadline),
            ),
            process_response=lambda response: process_create_response(
                response,
                client_connection=self._client_connection,
            ),
            deadline=deadline,
        )
        remaining_timeout(deadline)
        # Another thread can overwrite the connection's last_response_headers.
        # Read from this result so the hook gets matching headers and body.
        on_response = with_response_header_snapshot(response_hook, copy_body=True)
        if on_response is not None:
            on_response(result.get_response_headers(), result)
        return result

    def read_container(
        self,
        container_link: Any,
        request_options: Mapping[str, Any],
        *,
        response_hook: Optional[Callable[[Mapping[str, Any], Optional[CosmosDict]], None]] = None,
        kwargs: Optional[Mapping[str, Any]] = None,
        routing: Optional[OperationRouting] = None,
        deadline: Optional[float] = None,
    ) -> CosmosDict:
        """Read a container and return its properties.

        :param Any container_link: Container resource link.
        :param Mapping[str, Any] request_options: Internal read options.
        :keyword callable or None response_hook: Synchronous callback receiving copied headers and properties.
        :keyword Mapping[str, Any] or None kwargs: Remaining operation keywords forwarded to execution.
        :keyword OperationRouting or None routing: Routing from the caller; the read runs only if it
            and the read option check both allow it.
        :keyword float or None deadline: Monotonic deadline shared by preparation and execution.
        :return: Container properties with response headers.
        :rtype: ~azure.cosmos.CosmosDict
        """
        operation_kwargs = dict(kwargs or {})
        operation_kwargs.pop("response_hook", None)
        not_modified = False

        def process_response(response: BackendResponse) -> CosmosDict:
            nonlocal not_modified
            not_modified = response.status_code == 304
            return self._parse_response(response)

        routing = self._read_routing(routing, request_options, operation_kwargs)
        # Stop here if the time limit has already run out.
        remaining_timeout(deadline)
        result = self._backend.run_operation(
            build_request=lambda: build_read_container_prepared(
                container_link,
                request_options,
                kwargs=operation_kwargs,
            ),
            routing=routing,
            legacy_call=lambda: self._client_connection.ReadContainer(
                container_link,
                options=legacy_deadline_options(request_options, deadline),
                **legacy_deadline_kwargs(operation_kwargs, deadline),
            ),
            process_response=process_response,
            deadline=deadline,
        )
        # Reject late completion before invoking the response hook or returning success.
        remaining_timeout(deadline)
        on_response = with_response_header_snapshot(response_hook, copy_body=True)
        if on_response is not None:
            on_response(result.get_response_headers(), None if not_modified else result)
        return result

    def delete_container(
        self,
        container_link: Any,
        request_options: Mapping[str, Any],
        *,
        response_hook: Optional[Callable[[Mapping[str, Any], None], None]] = None,
        kwargs: Optional[Mapping[str, Any]] = None,
    ) -> None:
        """Delete a container.

        ``response_hook`` gets a copy of the response headers and None as the body.

        :param Any container_link: Container resource link.
        :param Mapping[str, Any] request_options: Internal deletion options.
        :keyword callable or None response_hook: Synchronous callback receiving copied headers and a None body.
        :keyword Mapping[str, Any] or None kwargs: Remaining operation keywords forwarded to execution.
        :return: None.
        :rtype: None
        """
        operation_kwargs = dict(kwargs or {})
        operation_kwargs.pop("response_hook", None)
        on_response = with_response_header_snapshot(response_hook)
        if on_response is not None:
            operation_kwargs["response_hook"] = on_response
        self._backend.run_operation(
            build_request=lambda: build_delete_container_prepared(
                container_link,
                request_options,
                kwargs=operation_kwargs,
            ),
            routing=container_change_routing(OP_DELETE_CONTAINER, request_options, operation_kwargs),
            legacy_call=lambda: self._client_connection.DeleteContainer(
                container_link,
                options=request_options,
                **operation_kwargs,
            ),
            process_response=lambda response: process_delete_response(
                response,
                client_connection=self._client_connection,
                response_hook=on_response,
            ),
        )

    def replace_container(
        self,
        container_link: Any,
        container_definition: Mapping[str, Any],
        request_options: Mapping[str, Any],
        *,
        response_hook: Optional[Callable[[Mapping[str, Any], CosmosDict], None]] = None,
        kwargs: Optional[Mapping[str, Any]] = None,
        deadline: Optional[float] = None,
    ) -> CosmosDict:
        """Replace a container's properties and return the new properties.

        ``response_hook`` gets copies, so changing them does not change the result.

        :param Any container_link: Container resource link.
        :param Mapping[str, Any] container_definition: Replacement container properties.
        :param Mapping[str, Any] request_options: Internal replacement options.
        :keyword float or None deadline: End time shared with the source container lookup.
        :keyword callable or None response_hook: Synchronous callback receiving copied headers and properties.
        :keyword Mapping[str, Any] or None kwargs: Remaining operation keywords forwarded to execution.
        :return: Replaced container properties with response headers.
        :rtype: ~azure.cosmos.CosmosDict
        """
        operation_kwargs = dict(kwargs or {})
        operation_kwargs.pop("response_hook", None)
        remaining_timeout(deadline)
        result = self._backend.run_operation(
            build_request=lambda: build_replace_container_prepared(
                container_link,
                container_definition,
                request_options,
                kwargs=operation_kwargs,
            ),
            routing=container_change_routing(OP_REPLACE_CONTAINER, request_options, operation_kwargs),
            deadline=deadline,
            legacy_call=lambda: self._client_connection.ReplaceContainer(
                container_link,
                collection=container_definition,
                options=request_options,
                **operation_kwargs,
            ),
            process_response=self._parse_response,
        )
        on_response = with_response_header_snapshot(response_hook, copy_body=True)
        if on_response is not None:
            on_response(result.get_response_headers(), result)
        return result
