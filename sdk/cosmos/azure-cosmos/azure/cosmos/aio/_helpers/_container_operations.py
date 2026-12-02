# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

"""Create, read, replace and delete containers asynchronously.

Response hooks run synchronously and receive headers from their own request.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Callable, Mapping, Optional

from ..._backend.capabilities import OperationRouting
from ..._backend.contracts import BackendResponse, PreparedRequest
from ..._backend.operations import (
    OP_CREATE_CONTAINER,
    OP_DELETE_CONTAINER,
    OP_REPLACE_CONTAINER,
)
from ..._cosmos_responses import CosmosDict
from ..._operation_deadline import legacy_deadline_kwargs, legacy_deadline_options, remaining_timeout, run_with_deadline
from ..._helpers._request_container import (
    build_create_container_prepared,
    build_delete_container_prepared,
    build_read_container_prepared,
    build_replace_container_prepared,
    container_change_routing,
)
from ..._helpers._container_operations import ContainerHelperBase
from ..._helpers._response_parse import (
    process_create_response,
    process_delete_response,
    with_response_header_snapshot,
)
from ..._helpers._wire_encoding import serialize_body_to_bytes
from .._backend.cosmos_backend import AsyncCosmosBackend


class AsyncContainerHelper(ContainerHelperBase):
    """Run container operations for the async client."""

    _backend: AsyncCosmosBackend

    async def create_container(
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
                database_link,
                container_definition,
                request_options,
                kwargs=operation_kwargs,
            )

        remaining_timeout(deadline)
        result = await run_with_deadline(
            lambda: self._backend.run_operation(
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
            ),
            deadline,
        )
        remaining_timeout(deadline)
        # Another task can overwrite the connection's last_response_headers.
        # Read from this result so the hook gets matching headers and body.
        on_response = with_response_header_snapshot(response_hook, copy_body=True)
        if on_response is not None:
            on_response(result.get_response_headers(), result)
        return result

    async def read_container(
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

        def build_request() -> PreparedRequest:
            return build_read_container_prepared(
                container_link,
                request_options,
                kwargs=operation_kwargs,
            )

        def process_response(response: BackendResponse) -> CosmosDict:
            nonlocal not_modified
            not_modified = response.status_code == 304
            return self._parse_response(response)

        routing = self._read_routing(routing, request_options, operation_kwargs)
        # Stop here if the time limit has already run out.
        remaining_timeout(deadline)
        result = await run_with_deadline(
            lambda: self._backend.run_operation(
                build_request=build_request,
                routing=routing,
                legacy_call=lambda: self._client_connection.ReadContainer(
                    container_link,
                    options=legacy_deadline_options(request_options, deadline),
                    **legacy_deadline_kwargs(operation_kwargs, deadline),
                ),
                process_response=process_response,
                deadline=deadline,
            ),
            deadline,
        )
        # Reject late completion before invoking the response hook or returning success.
        remaining_timeout(deadline)
        on_response = with_response_header_snapshot(response_hook, copy_body=True)
        if on_response is not None:
            on_response(result.get_response_headers(), None if not_modified else result)
        return result

    async def delete_container(
        self,
        container_link: Any,
        request_options: Mapping[str, Any],
        *,
        response_hook: Optional[Callable[[Mapping[str, Any], None], None]] = None,
        kwargs: Optional[Mapping[str, Any]] = None,
    ) -> None:
        """Delete the container and give the response hook headers with a None body.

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

        def build_request() -> PreparedRequest:
            return build_delete_container_prepared(
                container_link,
                request_options,
                kwargs=operation_kwargs,
            )

        await self._backend.run_operation(
            build_request=build_request,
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

    async def replace_container(
        self,
        container_link: Any,
        container_definition: Mapping[str, Any],
        request_options: Mapping[str, Any],
        *,
        response_hook: Optional[Callable[[Mapping[str, Any], CosmosDict], None]] = None,
        kwargs: Optional[Mapping[str, Any]] = None,
        deadline: Optional[float] = None,
    ) -> CosmosDict:
        """Replace container properties and give the response hook a separate copy.

        For example, if the hook edits the returned indexing policy, that edit
        does not change the properties returned to the customer app.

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

        def build_request() -> PreparedRequest:
            return build_replace_container_prepared(
                container_link,
                container_definition,
                request_options,
                kwargs=operation_kwargs,
            )

        remaining_timeout(deadline)
        result = await self._backend.run_operation(
            build_request=build_request,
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
