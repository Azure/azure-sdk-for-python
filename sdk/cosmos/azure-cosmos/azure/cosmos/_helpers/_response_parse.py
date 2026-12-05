# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Parse responses, record response headers and invoke response hooks."""

from __future__ import annotations
import inspect
import json
import math
from copy import deepcopy
from dataclasses import replace
from functools import partial
from typing import Any, Callable, Mapping, Optional

from azure.core.utils import CaseInsensitiveDict
from ._exceptions import (
    error_message_from_body,
    is_success_status,
    map_backend_response_to_exception,
)
from ._client_context import ClientLastResponseHeaders
from ._wire_encoding import format_ru_charge
from .._backend.contracts import BackendPage, BackendResponse
from .._cosmos_responses import CosmosDict
from .._operation_deadline import remaining_timeout

# Matches ``http_constants.HttpHeaders.RequestCharge``; inlined to avoid
# an extra import for a single string.
_REQUEST_CHARGE_HEADER = "x-ms-request-charge"
_DIAGNOSTICS_HEADER = "x-ms-cosmos-sdk-diagnostics"


def page_to_backend_response(page: BackendPage) -> BackendResponse:
    """Expose a page's response fields to the shared body and error parser.

    :param BackendPage page: Backend page carrying status, headers, body, and diagnostics.
    :return: A response containing the page's response fields.
    :rtype: ~azure.cosmos._backend.contracts.BackendResponse
    """
    return BackendResponse(
        status_code=page.status_code,
        sub_status=page.sub_status,
        headers=page.headers,
        body=page.body,
        diagnostics=page.diagnostics,
    )


def validate_response_hook_is_synchronous(response_hook: Any, operation: str) -> None:
    """Reject declared async hooks before an operation dispatches.

    A hook wrapped with ``functools.partial`` is checked all the way down, because
    calling the partial always calls the function inside it. A plain wrapper, such
    as one made with ``functools.wraps``, may run an async function to completion
    itself, so it is checked when it is called instead; see ``call_response_hook``.

    :param Any response_hook: The customer callback, or None.
    :param str operation: Public operation name used in the error.
    :raises TypeError: The callback is an async function or callable object.
    :rtype: None
    """
    hook = response_hook
    seen: set[int] = set()
    while hook is not None and id(hook) not in seen:
        seen.add(id(hook))
        if isinstance(hook, partial):
            hook = hook.func
            continue
        if any(
            inspect.iscoroutinefunction(candidate) or inspect.isasyncgenfunction(candidate)
            for candidate in (hook, getattr(hook, "__call__", None))
        ):
            raise TypeError(f"{operation} response_hook must be synchronous; async hooks are not supported.")
        hook = None


def call_response_hook(response_hook: Callable[..., Any], *args: Any) -> None:
    """Call a response hook, and raise if it turns out to be async.

    A plain function that wraps an async function looks synchronous until it is
    called. If the hook returns a coroutine or an async generator, the coroutine
    is closed so it never runs, and ``TypeError`` is raised. The request has
    already completed by then.

    :param callable response_hook: The customer callback.
    :param Any args: Arguments for the callback, such as the headers and the body.
    :return: None.
    :rtype: None
    :raises TypeError: The callback returned a coroutine or an async generator.
    """
    result = response_hook(*args)
    if inspect.iscoroutine(result):
        result.close()
    if inspect.isawaitable(result) or inspect.isasyncgen(result):
        raise TypeError(
            "response_hook returned a coroutine, so it is async and did not run; "
            "async hooks are not supported. The request has already completed."
        )


def with_response_header_snapshot(
    response_hook: Optional[Callable[[Mapping[str, Any], Any], None]],
    *,
    copy_body: bool = False,
) -> Optional[Callable[[Mapping[str, Any], Any], None]]:
    """Give the response hook copied headers and, when requested, a copied body.

    :param callable or None response_hook: Callback accepting response headers and a parsed body.
    :keyword bool copy_body: Whether to deep-copy the body before invoking the callback.
    :return: A snapshotting callback, or None when no callback was supplied.
    :rtype: callable or None
    """
    if response_hook is None:
        return None

    def on_response(headers: Mapping[str, Any], body: Any) -> None:
        call_response_hook(
            response_hook, _copy_response_headers(headers), deepcopy(body) if copy_body else body
        )

    return on_response


def process_create_response(
    response: BackendResponse,
    *,
    response_state: ClientLastResponseHeaders,
) -> CosmosDict:
    """Parse a container-creation response; HTTP 304 is treated as an error.

    :param BackendResponse response: Creation response to validate and parse.
    :keyword ClientLastResponseHeaders response_state: Historical client header view.
    :return: Parsed creation properties with response headers.
    :rtype: ~azure.cosmos.CosmosDict
    """
    if response.status_code == 304:
        raise map_backend_response_to_exception(response, message="Container creation returned HTTP 304, not success.")
    return process_backend_response(response, response_state=response_state)


def process_database_read_response(
    response: BackendResponse,
    *,
    response_state: ClientLastResponseHeaders,
    response_hook: Optional[Callable[[Mapping[str, Any], Any], None]] = None,
) -> CosmosDict:
    """Parse a database-read response. On HTTP 304 the hook receives None as the body.

    :param BackendResponse response: Database read response to parse.
    :keyword ClientLastResponseHeaders response_state: Historical client header view.
    :keyword callable or None response_hook: Callback receiving copied headers and the body, or None for HTTP 304.
    :return: Parsed database properties with response headers.
    :rtype: ~azure.cosmos.CosmosDict
    """

    def on_response(headers: Mapping[str, Any], body: Any) -> None:
        if response_hook is not None:
            call_response_hook(response_hook, headers, None if response.status_code == 304 else body)

    return process_backend_response(
        response,
        response_state=response_state,
        response_hook=on_response if response_hook is not None else None,
    )


def process_delete_response(
    response: BackendResponse,
    *,
    response_state: Optional[ClientLastResponseHeaders] = None,
    response_hook: Optional[Callable[[Mapping[str, Any], None], None]] = None,
) -> None:
    """Check a delete response, record its headers, and call the hook with None as the body.

    :param BackendResponse response: Deletion response to validate and parse.
    :keyword ClientLastResponseHeaders or None response_state: Optional client-owned header state to update.
    :keyword callable or None response_hook: Callback receiving response headers and a None body.
    :return: None.
    :rtype: None
    """
    result = process_backend_response(response, response_state=response_state)
    if response_hook is not None:
        call_response_hook(response_hook, result.get_response_headers(), None)


def process_backend_response(
    response: BackendResponse,
    *,
    response_state: Optional[ClientLastResponseHeaders] = None,
    response_hook: Optional[Callable[[Mapping[str, Any], Any], None]] = None,
) -> CosmosDict:
    """Translate a ``BackendResponse`` into a ``CosmosDict``.

    :param response: A response with UTF-8 JSON or an empty body. Invalid
        encoding and malformed JSON in a successful response raise errors.
    :type response: BackendResponse
    :keyword response_state: Optional historical client header view. Never read for this operation.
    :type response_state: Optional[ClientLastResponseHeaders]
    :keyword response_hook: Optional callable invoked once after parsing and
        result construction with ``(headers, parsed_body)``. Exceptions it
        raises reach the caller. The hook and the client each get their own
        copy of the headers; the body is not copied.
    :type response_hook: Optional[Callable[[Mapping[str, Any], Any], None]]
    :returns: A ``CosmosDict`` whose content is the parsed JSON (or
        ``{}`` for an accepted empty response) with response headers available
        through ``get_response_headers()``.
    :rtype: CosmosDict
    :raises CosmosHttpResponseError: For statuses outside 2xx other than 304. The
        typed subclass is chosen by ``map_backend_response_to_exception``.
    """
    headers = _copy_response_headers(response.headers or {})
    apply_request_charge_format(headers)
    apply_response_diagnostics(headers, response.diagnostics)

    if response_state is not None:
        response_state.last_response_headers = _copy_response_headers(headers)

    parsed = parse_response_body(replace(response, headers=headers))
    cosmos_dict = CosmosDict(parsed, response_headers=headers)
    if response_hook is not None:
        call_response_hook(response_hook, _copy_response_headers(headers), parsed)
    return cosmos_dict


def build_response_headers(response: BackendResponse) -> CaseInsensitiveDict:
    """Build normalized headers without mutating the response's header mapping.

    :param BackendResponse response: Response supplying headers and diagnostics.
    :return: Case-insensitive headers with formatted charge and diagnostics values.
    :rtype: ~azure.core.utils.CaseInsensitiveDict
    """
    headers = CaseInsensitiveDict(response.headers or {})
    apply_request_charge_format(headers)
    apply_response_diagnostics(headers, response.diagnostics)
    return headers


def parse_response_body(response: BackendResponse) -> Any:
    """Decode the success body or raise its mapped service/JSON error.

    :param BackendResponse response: Response supplying status and UTF-8 JSON bytes.
    :return: Decoded JSON, or an empty dictionary for an accepted empty response.
    :rtype: Any
    """
    # Accept conditional-read 304 separately from 2xx. An empty body becomes
    # {}; a nonempty body still goes through JSON decoding below.
    is_not_modified = response.status_code == 304

    if not is_not_modified and not is_success_status(response.status_code):
        message = error_message_from_body(response.body, response.status_code)
        raise map_backend_response_to_exception(response, message=message)

    if not response.body:
        # ``no_response=True`` returns an empty CosmosDict, not None.
        # This also handles an empty 304 body without synthesizing an ETag.
        parsed: Any = {}
    else:
        # When utf8_decoding_mode asks for lossy decoding, invalid UTF-8 bytes
        # were already replaced before this point.
        parsed = json.loads(response.body.decode("utf-8"))

    return parsed


def _copy_response_headers(headers: Mapping[str, Any]) -> CaseInsensitiveDict:
    """Reuse string header values while copying mutable adapter-response values.

    :param Mapping[str, Any] headers: Headers to snapshot.
    :return: Case-insensitive headers isolated from mutable source values.
    :rtype: ~azure.core.utils.CaseInsensitiveDict
    """
    snapshot = CaseInsensitiveDict()
    for key, value in headers.items():
        # A str subclass can carry mutable attributes and must still be copied.
        snapshot[key] = value if type(value) is str else deepcopy(value)  # pylint: disable=unidiomatic-typecheck
    return snapshot


def apply_request_charge_format(headers: CaseInsensitiveDict) -> None:
    """Format a numeric request charge as header text. Leave strings and missing charges unchanged.

    :param headers: Response headers to update in place.
    :type headers: CaseInsensitiveDict
    """
    raw = headers.get(_REQUEST_CHARGE_HEADER)
    if raw is None or isinstance(raw, str):
        return
    headers[_REQUEST_CHARGE_HEADER] = format_ru_charge(float(raw))


def apply_response_diagnostics(headers: CaseInsensitiveDict, diagnostics: Any) -> None:
    """Add a supplied diagnostic value to this header mapping; skip None.

    :param CaseInsensitiveDict headers: Header mapping updated in place.
    :param Any diagnostics: Diagnostic value to stringify, or None to leave headers unchanged.
    :return: None.
    :rtype: None
    """
    if diagnostics is None:
        return
    if isinstance(diagnostics, str):
        headers[_DIAGNOSTICS_HEADER] = diagnostics
        return
    headers[_DIAGNOSTICS_HEADER] = str(diagnostics)


def complete_item_response(
    result: CosmosDict,
    response_hook: Optional[Callable[[Mapping[str, Any], CosmosDict], None]],
    deadline: Optional[float],
) -> CosmosDict:
    """Check the time limit, then call the hook once with copies of the headers and body.

    :param CosmosDict result: Parsed item result returned unchanged.
    :param callable or None response_hook: Callback receiving isolated header and body snapshots.
    :param float or None deadline: Monotonic deadline checked before invoking the callback.
    :return: The original item result.
    :rtype: ~azure.cosmos.CosmosDict
    """
    remaining_timeout(deadline)
    if response_hook is not None:
        headers = result.get_response_headers()
        body = CosmosDict(
            deepcopy(dict(result)) if len(result) else {},
            response_headers=CaseInsensitiveDict(headers),
        )
        call_response_hook(response_hook, CaseInsensitiveDict(headers), body)
    return result


class ResponseHeaderAccumulator:
    """Combine the response headers of several pages into one set.

    Request charges "1.0" and "2.0" become "3.0". Diagnostic strings are joined;
    other headers keep their latest value. Empty pages still add their headers.
    """

    def __init__(self) -> None:
        self.headers = CaseInsensitiveDict()
        self.charge = 0.0
        self.diagnostics: list[str] = []

    def __call__(self, headers: Mapping, _: Any) -> None:
        headers = CaseInsensitiveDict(headers)
        charge = headers.get("x-ms-request-charge")
        if charge is not None:
            self.charge += float(charge)
            if not math.isfinite(self.charge):
                raise ValueError("The service returned a non-finite request charge.")
        diagnostic = headers.get("x-ms-cosmos-sdk-diagnostics")
        if diagnostic is not None:
            self.diagnostics.append(diagnostic)
        self.headers.update(headers)
        self.headers["x-ms-request-charge"] = str(self.charge)
        if self.diagnostics:
            self.headers["x-ms-cosmos-sdk-diagnostics"] = "; ".join(self.diagnostics)
