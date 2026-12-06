# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Map service errors to Cosmos exceptions.

The exception's response provides status, headers, reason, text and body,
but is not a full HTTP response.
"""
from __future__ import annotations

from typing import Any, Mapping, Optional

from azure.core.exceptions import ODataV4Format

from .._backend.contracts import BackendResponse
from .._backend.errors import UNSUPPORTED_AGGREGATE_QUERY_MESSAGE
from .._response_decoding import decode_response_body_for_status
from ..exceptions import (
    CosmosAccessConditionFailedError,
    CosmosHttpResponseError,
    CosmosResourceExistsError,
    CosmosResourceNotFoundError,
)


class _ResponseAdapter:
    """Minimal ``HttpResponse``-shaped wrapper around a ``BackendResponse``.

    Provides ``status_code``, ``headers``, ``reason``, ``text()``, and ``body()``.
    It keeps a reference to the response and its headers; it does not copy them.
    """

    def __init__(self, backend_response: BackendResponse) -> None:
        """Expose response fields used by Cosmos exception construction."""
        self._inner = backend_response
        self.status_code = backend_response.status_code
        self.headers = backend_response.headers if backend_response.headers is not None else {}
        # ``HttpResponseError.__init__`` reads ``response.reason``; the
        # Cosmos service rarely sends a meaningful reason phrase, so
        # use an empty string as the neutral value.
        self.reason = ""

    def text(self, encoding: Optional[str] = None) -> str:
        """Return the response body as decoded text.

        Replace undecodable bytes; fall back to UTF-8 replacement decoding
        when the requested encoding cannot be found.

        :param encoding: Text encoding (defaults to UTF-8).
        :type encoding: Optional[str]
        :returns: Decoded body, or an empty string for an empty body.
        :rtype: str
        """
        if not self._inner.body:
            return ""
        try:
            return self._inner.body.decode(encoding or "utf-8")
        except UnicodeDecodeError:
            return self._inner.body.decode(encoding or "utf-8", errors="replace")
        except LookupError:
            return self._inner.body.decode("utf-8", errors="replace")

    def body(self) -> bytes:
        """Return the raw response body bytes (may be ``b""``).

        :return: The wrapped response's unmodified body bytes.
        :rtype: bytes
        """
        return self._inner.body


def backend_response_from_exception(error: BaseException) -> Optional[BackendResponse]:
    """Return the BackendResponse wrapped by an error from map_backend_response_to_exception.

    Other errors, such as a client timeout, wrap no response and return None.

    :param BaseException error: Exception that may carry the SDK's backend response adapter.
    :return: The wrapped backend response, or None for other response types.
    :rtype: ~azure.cosmos._backend.contracts.BackendResponse or None
    """
    response = getattr(error, "response", None)
    # This accessor intentionally unwraps the adapter defined in this module.
    return response._inner if isinstance(response, _ResponseAdapter) else None  # pylint: disable=protected-access


# Status code -> typed exception class.
_STATUS_TO_EXCEPTION = {
    409: CosmosResourceExistsError,
    404: CosmosResourceNotFoundError,
    412: CosmosAccessConditionFailedError,
}


class _RequestEntityTooLargeFormat(ODataV4Format):
    """Supply a missing code for a 413 response with a nonempty list of error strings.

    Keep an existing code or nested ``error`` unchanged. Otherwise, set the
    exception code to ``RequestEntityTooLarge`` without modifying the response.

    :param json_object: Decoded error body.
    :type json_object: Mapping[str, Any]
    """

    def __init__(self, json_object: Mapping[str, Any]) -> None:
        if (
            isinstance(json_object, Mapping)
            and "error" not in json_object
            and not json_object.get("code")
        ):
            errors = json_object.get("Errors")
            if (
                isinstance(errors, list)
                and errors
                and all(isinstance(error, str) for error in errors)
            ):
                json_object = {
                    **json_object,
                    "code": "RequestEntityTooLarge",
                    "message": json_object.get("message") or "\n".join(errors),
                }
        super().__init__(json_object)


class _UnsupportedAggregateQueryFormat(ODataV4Format):
    """Replace the service's "Upgrade your SDK" text for aggregate queries this SDK does not support.

    The response itself is not changed.
    """

    def __init__(self, json_object: Mapping[str, Any]) -> None:
        super().__init__(json_object)
        upgrade_message = (
            "Query contains 1 or more unsupported features. "
            "Upgrade your SDK to a version that does support the requested features:"
        )
        if (
            isinstance(self.message, str)
            and self.message.startswith(upgrade_message)
            and any(
                f"Query contained {feature}, which the calling client does not support." in self.message
                for feature in ("Aggregate", "NonValueAggregate")
            )
        ):
            self.message = self.message.replace(upgrade_message, UNSUPPORTED_AGGREGATE_QUERY_MESSAGE, 1)


def map_backend_response_to_exception(
    response: BackendResponse,
    *,
    message: str = "",
) -> CosmosHttpResponseError:
    """Build the typed ``CosmosHttpResponseError`` subclass for an error response.

    Return the exception without raising it or changing the response.

    :param response: The ``BackendResponse`` the caller has classified as an error.
    :type response: BackendResponse
    :keyword str message: Server-provided error message text.
    :returns: An instance of the typed subclass for the status code, or
        ``CosmosHttpResponseError`` for unmapped codes.
    :rtype: CosmosHttpResponseError
    """
    exception_class = _STATUS_TO_EXCEPTION.get(
        response.status_code, CosmosHttpResponseError
    )
    response_adapter = _ResponseAdapter(response)

    # Pass sub_status only when it is set. Some responses carry it as a field
    # but not as a header.
    exception_kwargs: dict = {}
    if response.sub_status:
        exception_kwargs["sub_status"] = response.sub_status
    if response.status_code == 413:
        exception_kwargs["error_format"] = _RequestEntityTooLargeFormat
    elif (
        response.status_code == 400
        and response_adapter.headers.get("x-ms-substatus", response.sub_status) in (1004, "1004")
    ):
        exception_kwargs["error_format"] = _UnsupportedAggregateQueryFormat

    return exception_class(
        status_code=response.status_code,
        message=message,
        response=response_adapter,
        **exception_kwargs,
    )


def error_message_from_body(body: bytes, status_code: int) -> str:
    """Return the decoded error body, not just its message field.

    An empty body becomes an empty string. Undecodable bytes in an HTTP error
    body are replaced rather than masking the service error.

    :param bytes body: The raw response body.
    :param int status_code: The HTTP response status.
    :return: The decoded error text.
    :rtype: str
    """
    if not body:
        return ""
    return decode_response_body_for_status(body, status_code)


def is_success_status(status_code: int) -> bool:
    """Return whether ``status_code`` is in the 2xx success range (200..299).

    :param int status_code: HTTP response status to classify.
    :return: Whether the status is at least 200 and less than 300.
    :rtype: bool
    """
    return 200 <= status_code < 300
