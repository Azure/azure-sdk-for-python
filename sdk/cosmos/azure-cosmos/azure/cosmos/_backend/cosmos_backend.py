# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Synchronous backend interface for prepared operations and page fetches.

Unsupported operations and failures propagate without fallback to another backend.
"""

from __future__ import annotations

import abc
from typing import TYPE_CHECKING, Any, Callable, Iterator, Optional

from .capabilities import OperationRouting
from .contracts import (
    BackendResponse,
    ContainerMetadata,
    PreparedPageRequest,
    PreparedRequest,
    BackendPage,
)
from .errors import BindingProtocolError

if TYPE_CHECKING:
    from azure.cosmos._rust import _ItemFeedCursor


class CosmosBackend(abc.ABC):
    """Interface for synchronous execution of requests and pages."""

    #: Backend name, such as "rust"; is_rust_backend reads it. Subclasses
    #: set it from the constants module.
    name: str = "abstract"

    def close(self) -> None:
        """Release the adapter's resources. The default does nothing."""

    @abc.abstractmethod
    def execute(
        self, prepared: PreparedRequest, *, deadline: Optional[float] = None
    ) -> BackendResponse:
        """Execute a prepared request and return a response for the caller to parse.

        A successful empty body is valid; a missing response is not. A supplied deadline is an
        absolute monotonic time, not a duration.

        :param prepared: Operation inputs to send.
        :type prepared: ~azure.cosmos._backend.contracts.PreparedRequest
        :keyword deadline: Absolute monotonic deadline, or None for no caller deadline.
        :paramtype deadline: float or None
        :return: Response before public result processing.
        :rtype: ~azure.cosmos._backend.contracts.BackendResponse
        """
        ...

    def get_container_metadata(
        self, container_link: str, *, deadline: Optional[float] = None, op: Optional[str] = None
    ) -> ContainerMetadata:
        """Get the container resource ID and partition-key definition for the requesting operation.

        :param container_link: Container resource address.
        :type container_link: str
        :keyword deadline: Absolute monotonic deadline, or None.
        :paramtype deadline: float or None
        :keyword op: Operation requiring metadata, or None when not associated with an operation.
        :paramtype op: str or None
        :return: Container resource ID and partition-key definition; the base implementation raises.
        :rtype: ~azure.cosmos._backend.contracts.ContainerMetadata
        """
        raise NotImplementedError("This backend does not provide container metadata")

    def run_operation(
        self,
        *,
        routing: OperationRouting,
        build_request: Callable[[], PreparedRequest],
        process_response: Callable[[BackendResponse], Any],
        legacy_call: Optional[Callable[[], Any]] = None,  # pylint: disable=unused-argument
        deadline: Optional[float] = None,
    ) -> Any:
        """Check routing support, execute the prepared request, and process its response.

        :keyword routing: Operation capability to validate before building the request.
        :paramtype routing: ~azure.cosmos._backend.capabilities.OperationRouting
        :keyword build_request: Factory for the prepared operation.
        :paramtype build_request: typing.Callable[[], azure.cosmos._backend.contracts.PreparedRequest]
        :keyword process_response: Callback converting the response to the caller's result.
        :paramtype process_response: typing.Callable
        :keyword legacy_call: Used only by the test-only LegacyBackend; ignored here.
        :paramtype legacy_call: typing.Callable or None
        :keyword deadline: Absolute monotonic deadline, or None.
        :paramtype deadline: float or None
        :return: Result of the response-processing callback.
        :rtype: typing.Any
        """
        routing.require_rust_support()
        prepared = build_request()
        if prepared.op != routing.op:
            raise BindingProtocolError(
                f"Prepared operation {prepared.op!r} does not match {routing.op!r}"
            )
        response = self.execute(prepared, deadline=deadline)
        return process_response(response)

    def run_page_operation(
        self,
        *,
        routing: OperationRouting,
        build_request: Callable[[], PreparedPageRequest],
        process_response: Callable[[BackendPage], Any],
        legacy_call: Optional[Callable[[], Any]] = None,  # pylint: disable=unused-argument
        deadline: Optional[float] = None,
    ) -> Any:
        """Check routing and page support, then fetch and process one page.

        :keyword routing: Operation capability to validate before preparing the page.
        :paramtype routing: ~azure.cosmos._backend.capabilities.OperationRouting
        :keyword build_request: Factory for the prepared page request.
        :paramtype build_request: typing.Callable[[], azure.cosmos._backend.contracts.PreparedPageRequest]
        :keyword process_response: Callback converting the fetched page to the caller's result.
        :paramtype process_response: typing.Callable
        :keyword legacy_call: Used only by the test-only LegacyBackend; ignored here.
        :paramtype legacy_call: typing.Callable or None
        :keyword deadline: Absolute monotonic deadline, or None.
        :paramtype deadline: float or None
        :return: Result of processing the first backend page.
        :rtype: typing.Any
        """
        routing.require_rust_support()
        prepared = build_request()
        if prepared.op != routing.op:
            raise BindingProtocolError(
                f"Prepared operation {prepared.op!r} does not match {routing.op!r}"
            )
        self.validate_page_request(prepared)
        pages = self.execute_pages(prepared, deadline=deadline)
        try:
            page = next(pages)
        except StopIteration as error:
            raise BindingProtocolError(
                f"{type(self).__name__} returned no page for {routing.op!r}"
            ) from error
        finally:
            close = getattr(pages, "close", None)
            if close is not None:
                close()
        return process_response(page)

    def execute_pages(
        self, prepared: PreparedPageRequest, *, deadline: Optional[float] = None
    ) -> Iterator[BackendPage]:
        """Yield one backend page per fetch, using the supplied cursor and remaining time if
        present.

        :param prepared: Inputs for one page fetch.
        :type prepared: ~azure.cosmos._backend.contracts.PreparedPageRequest
        :keyword deadline: Absolute monotonic deadline, or None.
        :paramtype deadline: float or None
        :return: Iterator of backend pages; the base implementation raises.
        :rtype: typing.Iterator[azure.cosmos._backend.contracts.BackendPage]
        """
        raise NotImplementedError("execute_pages is not implemented by this backend.")

    def validate_page_request(self, prepared: PreparedPageRequest) -> None:
        """Perform page preflight without a driver acquisition or page fetch.

        :param prepared: Page request to validate; this base hook performs no checks.
        :type prepared: ~azure.cosmos._backend.contracts.PreparedPageRequest
        """

    def create_item_feed_cursor(self) -> _ItemFeedCursor:
        """Create a feed cursor without acquiring a driver handle or fetching a page.

        :return: Empty feed cursor; the base implementation raises.
        :rtype: ~azure.cosmos._rust._ItemFeedCursor
        """
        raise NotImplementedError("This client does not support reading item pages.")
