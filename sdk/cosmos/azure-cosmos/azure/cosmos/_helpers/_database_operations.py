# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Create, read and delete databases. Get-or-create uses one deadline for all
requests and calls the response hook only for the final successful result.
"""

from __future__ import annotations

from typing import Any, Callable, Mapping, Optional

from .. import exceptions
from .._backend.capabilities import OperationRouting
from .._backend.cosmos_backend import CosmosBackend

from .._backend.operations import (
    OP_CREATE_DATABASE,
    OP_DELETE_DATABASE,
    OP_READ_DATABASE,
)
from .._cosmos_responses import CosmosDict
from .._operation_deadline import legacy_deadline_kwargs, legacy_deadline_options, remaining_timeout
from ._client_context import ClientLastResponseHeaders
from ._resource_validation import validate_resource
from .._helpers._request_database import (
    build_create_database_prepared,
    build_delete_database_prepared,
    build_read_database_prepared,
    database_existence_read_options,
    database_read_or_delete_routing,
    is_create_database_supported,
)
from .._helpers._response_parse import (
    process_backend_response,
    process_database_read_response,
    process_delete_response,
    validate_response_hook_is_synchronous,
    with_response_header_snapshot,
)


class DatabaseHelperBase:
    """State and response parsing shared by the sync and async database helpers."""

    def __init__(
        self, client_connection: Any, backend: Any, *,
        response_state: Optional[ClientLastResponseHeaders] = None,
    ) -> None:
        """Store the client connection, the backend and the optional response-header state.

        :param Any client_connection: The client's connection object.
        :param Any backend: The backend that sends the requests.
        :keyword ClientLastResponseHeaders or None response_state: Where to save the last response headers.
        """
        self._client_connection = client_connection
        self._backend = backend
        self._response_state = response_state

    def _parse_response(self, response: Any) -> CosmosDict:
        """Turn a create or read response into database properties and save its headers.

        The headers are saved in ``response_state`` when it is set, otherwise on
        the client connection.

        :param Any response: The response returned by the backend.
        :return: Database properties with response headers.
        :rtype: ~azure.cosmos.CosmosDict
        """
        return process_backend_response(
            response,
            client_connection=self._client_connection if self._response_state is None else None,
            response_state=self._response_state,
        )


class DatabaseHelper(DatabaseHelperBase):
    """Run database operations for the sync client."""

    _backend: CosmosBackend

    def create_database(
        self,
        database: dict[str, Any],
        request_options: Mapping[str, Any],
        *,
        response_hook: Optional[Callable[[Mapping[str, Any], CosmosDict], None]] = None,
        kwargs: Optional[Mapping[str, Any]] = None,
        deadline: Optional[float] = None,
    ) -> CosmosDict:
        """Create one database and return its properties.

        The deadline covers building and sending the request. On success,
        ``response_hook`` is called once with copies of the response headers and
        the created database.

        :param dict[str, Any] database: Database properties containing its ID.
        :param Mapping[str, Any] request_options: Internal creation options.
        :keyword callable or None response_hook: Synchronous callback receiving copied headers and properties.
        :keyword Mapping[str, Any] or None kwargs: Remaining operation keywords forwarded to execution.
        :keyword float or None deadline: Monotonic deadline covering preparation and execution.
        :return: Created database properties with response headers.
        :rtype: ~azure.cosmos.CosmosDict
        """
        operation_kwargs = dict(kwargs or {})
        operation_kwargs.pop("response_hook", None)
        if response_hook is not None and not callable(response_hook):
            raise TypeError("create_database response_hook must be callable or None.")
        validate_response_hook_is_synchronous(response_hook, "create_database")
        hook = with_response_header_snapshot(response_hook, copy_body=True)
        request_options = dict(request_options)
        remaining_timeout(deadline)
        result = self._backend.run_operation(
            build_request=lambda: build_create_database_prepared(
                database,
                request_options,
                kwargs=operation_kwargs,
            ),
            routing=OperationRouting(
                OP_CREATE_DATABASE,
                is_create_database_supported(request_options, operation_kwargs),
            ),
            legacy_call=lambda: self._client_connection.CreateDatabase(
                database=database,
                options=legacy_deadline_options(request_options, deadline),
                **legacy_deadline_kwargs(operation_kwargs, deadline),
            ),
            process_response=self._parse_response,
            deadline=deadline,
        )
        remaining_timeout(deadline)
        if hook is not None:
            hook(result.get_response_headers(), result)
        return result

    def read_database(
        self,
        database_id: Any,
        request_options: Mapping[str, Any],
        *,
        response_hook: Optional[
            Callable[[Mapping[str, Any], Optional[dict[str, Any]]], None]
        ] = None,
        kwargs: Optional[Mapping[str, Any]] = None,
        deadline: Optional[float] = None,
    ) -> CosmosDict:
        """Read one database's properties.

        The hook receives a copy of the response headers and the parsed body.
        For HTTP 304 (not modified), it receives None instead of a body.

        :param Any database_id: Name of the database to read.
        :param Mapping[str, Any] request_options: Internal read options.
        :keyword callable or None response_hook: Synchronous callback receiving headers and body, or None for HTTP 304.
        :keyword Mapping[str, Any] or None kwargs: Remaining operation keywords forwarded to execution.
        :keyword float or None deadline: Monotonic deadline covering preparation and execution.
        :return: Database properties with response headers.
        :rtype: ~azure.cosmos.CosmosDict
        """
        if response_hook is not None and not callable(response_hook):
            raise TypeError("read_database response_hook must be callable or None.")
        validate_response_hook_is_synchronous(response_hook, "read_database")
        response_hook = with_response_header_snapshot(response_hook)
        operation_kwargs = dict(kwargs or {})
        operation_kwargs.pop("response_hook", None)
        if response_hook is not None:
            operation_kwargs["response_hook"] = response_hook
        remaining_timeout(deadline)
        result = self._backend.run_operation(
            build_request=lambda: build_read_database_prepared(
                database_id,
                request_options,
                kwargs=operation_kwargs,
            ),
            routing=database_read_or_delete_routing(OP_READ_DATABASE, request_options, operation_kwargs),
            legacy_call=lambda: self._client_connection.ReadDatabase(
                "dbs/{}".format(database_id),
                options=legacy_deadline_options(request_options, deadline),
                **legacy_deadline_kwargs(operation_kwargs, deadline),
            ),
            process_response=lambda response: process_database_read_response(
                response,
                client_connection=self._client_connection,
                response_hook=response_hook,
            ),
            deadline=deadline,
        )
        remaining_timeout(deadline)
        return result

    def delete_database(
        self,
        database_link: Any,
        request_options: Mapping[str, Any],
        *,
        response_hook: Optional[Callable[[Mapping[str, Any]], None]] = None,
        kwargs: Optional[Mapping[str, Any]] = None,
    ) -> None:
        """Delete a database.

        The response is still parsed so service errors and response headers are
        handled before this method returns ``None``.

        :param Any database_link: Database resource link to delete.
        :param Mapping[str, Any] request_options: Internal deletion options.
        :keyword callable or None response_hook: Synchronous callback receiving copied response headers.
        :keyword Mapping[str, Any] or None kwargs: Remaining operation keywords forwarded to execution.
        :return: None.
        :rtype: None
        """
        operation_kwargs = dict(kwargs or {})
        operation_kwargs.pop("response_hook", None)
        if response_hook is not None and not callable(response_hook):
            raise TypeError("delete_database response_hook must be callable or None.")
        validate_response_hook_is_synchronous(response_hook, "delete_database")
        on_response = with_response_header_snapshot(
            (lambda headers, _body: response_hook(headers)) if response_hook is not None else None
        )
        if on_response is not None:
            operation_kwargs["response_hook"] = on_response
        self._backend.run_operation(
            build_request=lambda: build_delete_database_prepared(
                database_link,
                request_options,
                kwargs=operation_kwargs,
            ),
            routing=database_read_or_delete_routing(OP_DELETE_DATABASE, request_options, operation_kwargs),
            legacy_call=lambda: self._client_connection.DeleteDatabase(
                database_link,
                options=request_options,
                **operation_kwargs,
            ),
            process_response=lambda response: process_delete_response(
                response,
                client_connection=self._client_connection,
                response_hook=on_response,
            ),
        )

    def create_database_if_not_exists(
        self,
        database: dict[str, Any],
        request_options: Mapping[str, Any],
        *,
        response_hook: Optional[Callable[[Mapping[str, Any], CosmosDict], None]] = None,
        kwargs: Optional[Mapping[str, Any]] = None,
        deadline: Optional[float] = None,
    ) -> CosmosDict:
        """Return the database, creating it only if it does not exist yet.

        The database is read first and created only when the read returns "not
        found" (HTTP 404). Running the same setup code twice therefore returns
        the existing database instead of failing with "already exists". The
        read does not send the throughput options (``offerThroughput``,
        ``autoUpgradePolicy``); only the create sends them.

        All options are checked before the first request, and one deadline
        covers every step. If another caller creates the database between the
        read and the create, the database is read once more. If that read
        fails, its error is raised and no second create is tried.
        ``response_hook`` is called once at the end with copies of the final
        response headers and properties.

        :param dict[str, Any] database: Database properties containing the ID to read or create.
        :param Mapping[str, Any] request_options: Creation options, filtered for existence reads.
        :keyword callable or None response_hook: Synchronous callback receiving copied final headers and properties.
        :keyword Mapping[str, Any] or None kwargs: Remaining operation keywords shared by the workflow.
        :keyword float or None deadline: Monotonic deadline shared by all workflow steps.
        :return: Existing or newly created database properties with response headers.
        :rtype: ~azure.cosmos.CosmosDict
        """
        validate_resource(database)
        if response_hook is not None and not callable(response_hook):
            raise TypeError("create_database_if_not_exists response_hook must be callable or None.")
        validate_response_hook_is_synchronous(response_hook, "create_database_if_not_exists")
        hook = with_response_header_snapshot(response_hook, copy_body=True)
        request_options = dict(request_options)
        operation_kwargs = dict(kwargs or {})
        operation_kwargs.pop("response_hook", None)
        read_options = database_existence_read_options(request_options, operation_kwargs)
        # The read and the create accept the same options, so the options are
        # checked once, before the first request.
        options_supported = is_create_database_supported(request_options, operation_kwargs)

        def read_database() -> CosmosDict:
            remaining_timeout(deadline)
            return self._backend.run_operation(
                build_request=lambda: build_read_database_prepared(
                    database["id"],
                    read_options,
                    kwargs=operation_kwargs,
                ),
                routing=OperationRouting(
                    OP_READ_DATABASE,
                    options_supported,
                    capability="create_database_if_not_exists",
                ),
                legacy_call=lambda: self._client_connection.ReadDatabase(
                    "dbs/{}".format(database["id"]),
                    options=legacy_deadline_options(read_options, deadline),
                    **legacy_deadline_kwargs(operation_kwargs, deadline),
                ),
                process_response=self._parse_response,
                deadline=deadline,
            )

        try:
            result = read_database()
        except exceptions.CosmosResourceNotFoundError:
            try:
                remaining_timeout(deadline)
                result = self._backend.run_operation(
                    build_request=lambda: build_create_database_prepared(
                        database,
                        request_options,
                        kwargs=operation_kwargs,
                    ),
                    routing=OperationRouting(
                        OP_CREATE_DATABASE,
                        options_supported,
                        capability="create_database_if_not_exists",
                    ),
                    legacy_call=lambda: self._client_connection.CreateDatabase(
                        database=database,
                        options=legacy_deadline_options(request_options, deadline),
                        **legacy_deadline_kwargs(operation_kwargs, deadline),
                    ),
                    process_response=self._parse_response,
                    deadline=deadline,
                )
            except exceptions.CosmosResourceExistsError:
                result = read_database()
        remaining_timeout(deadline)
        if hook is not None:
            hook(result.get_response_headers(), result)
        return result
