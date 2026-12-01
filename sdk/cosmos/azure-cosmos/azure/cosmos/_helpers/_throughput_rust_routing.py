# Copyright (c) 2014 Microsoft Corporation
# Licensed under the MIT License. See License.txt in the project root for license information.
"""Check support for throughput operations, build offer requests and parse their responses."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Mapping, cast

from azure.core.utils import CaseInsensitiveDict

from .._backend.constants import is_rust_backend
from .._backend.contracts import PreparedRequest
from .._constants import _Constants as Constants
from .._cosmos_responses import CosmosDict, CosmosList
from ._request_settings import overrides_driver_owned_header
from ._request_throughput import build_get_throughput_request, build_replace_throughput_request
from ._response_parse import process_backend_response


def can_use_rust_backend_for_get_throughput(
    *, backend: Any, options: Mapping[str, Any], kwargs: Mapping[str, Any]
) -> bool:
    """Return whether the configured backend can run the prepared offer query.

    The lookup requires the Rust backend, no availability strategy, no
    overrides of reserved headers and no extra keywords other than tracing.

    :keyword Any backend: The client's backend.
    :keyword Mapping[str, Any] options: Internal options to check.
    :keyword Mapping[str, Any] kwargs: Remaining call keywords; only tracing keywords are accepted.
    :return: True when every option is supported.
    :rtype: bool
    """
    if not is_rust_backend(backend):
        return False
    if options.get(Constants.Kwargs.AVAILABILITY_STRATEGY) is not None:
        return False
    if overrides_driver_owned_header(options):
        return False
    return all(name in ("tracing_options", "tracing_attributes") for name in kwargs)


def build_get_throughput_from_connection(
    *,
    client_connection: Any,
    resource_link: str,
    offer_query: Mapping[str, Any],
    options: Mapping[str, Any],
) -> PreparedRequest:
    """Build the offer query request with the client's default headers. Nothing is sent.

    :keyword Any client_connection: Connection supplying default headers.
    :keyword str resource_link: Link of the container or database that owns the offer.
    :keyword Mapping[str, Any] offer_query: Query specification locating the resource's offer.
    :keyword Mapping[str, Any] options: Internal offer-query request options.
    :return: The prepared offer query.
    :rtype: ~azure.cosmos._backend.contracts.PreparedRequest
    """
    return build_get_throughput_request(
        resource_link=resource_link,
        offer_query=offer_query,
        request_options=options,
        default_headers=client_connection.default_headers,
    )


def process_get_throughput_response(backend_response: Any, *, client_connection: Any) -> CosmosList:
    """Turn the offer query response into a CosmosList and save its headers on the connection.

    The list keeps the headers of this response, so a later call on the same
    client cannot change the headers read from this result.

    :param Any backend_response: Backend offer-query response to parse.
    :keyword Any client_connection: Connection whose last response headers are updated.
    :return: Parsed offer dictionaries with operation-owned response headers.
    :rtype: ~azure.cosmos.CosmosList
    """
    parsed = process_backend_response(
        backend_response,
        client_connection=client_connection,
        response_hook=None,
    )
    return CosmosList(
        parse_get_throughput_payload(cast(Mapping[str, Any], parsed)),
        response_headers=parsed.get_response_headers(),
    )


def offer_response_headers(result: Any, client_connection: Any) -> CaseInsensitiveDict:
    """Return a copy of the response headers of this result.

    A CosmosDict or CosmosList carries the headers of its own response. A plain
    list has no headers of its own, so the connection's last response headers
    are used.

    :param Any result: Offer query or replacement result.
    :param Any client_connection: Connection whose last response headers are used for a plain list.
    :return: A copy of the response headers.
    :rtype: ~azure.core.utils.CaseInsensitiveDict
    """
    if isinstance(result, (CosmosDict, CosmosList)):
        return deepcopy(result.get_response_headers())
    return CaseInsensitiveDict(deepcopy(client_connection.last_response_headers))


def parse_get_throughput_payload(payload: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Return copied offer dictionaries from a decoded {"Offers": [...]} response body.

    Raises ValueError when Offers is not a list or an entry is not an object.

    :param Mapping[str, Any] payload: Decoded response containing an Offers list.
    :return: Shallow copies of the validated offer dictionaries.
    :rtype: list[dict[str, Any]]
    """
    raw_offers = payload.get("Offers")
    if not isinstance(raw_offers, list):
        raise ValueError("The throughput response did not contain a valid list of offers.")
    offers: list[dict[str, Any]] = []
    for index, offer in enumerate(raw_offers):
        if not isinstance(offer, Mapping):
            raise ValueError(f"The throughput response contained an invalid offer at index {index}.")
        offers.append(dict(offer))
    return offers


def can_use_rust_replace_throughput(
    *,
    backend: Any,
    options: Mapping[str, Any],
    kwargs: Mapping[str, Any],
) -> bool:
    """Return whether the SDK can replace the throughput with these options.

    A replace first reads the offer and then writes it back, so it uses the
    same check as the read.

    :keyword Any backend: The client's backend.
    :keyword Mapping[str, Any] options: Internal options to check.
    :keyword Mapping[str, Any] kwargs: Remaining call keywords; only tracing keywords are accepted.
    :return: True when every option is supported.
    :rtype: bool
    """
    return can_use_rust_backend_for_get_throughput(backend=backend, options=options, kwargs=kwargs)


def build_replace_throughput_from_connection(
    *,
    client_connection: Any,
    resource_link: str,
    offer: Mapping[str, Any],
    options: Mapping[str, Any],
) -> PreparedRequest:
    """Build the offer replace request with the client's default headers. Nothing is sent.

    :keyword Any client_connection: Connection supplying default headers.
    :keyword str resource_link: Link of the container or database that owns the offer.
    :keyword Mapping[str, Any] offer: Replacement offer body containing its self-link.
    :keyword Mapping[str, Any] options: Internal replacement request options.
    :return: The prepared offer replacement.
    :rtype: ~azure.cosmos._backend.contracts.PreparedRequest
    """
    return build_replace_throughput_request(
        resource_link=resource_link,
        offer_body=offer,
        request_options=options,
        default_headers=client_connection.default_headers,
    )


def process_replace_throughput_response(backend_response: Any, *, client_connection: Any) -> Any:
    """Turn the offer replace response into a CosmosDict and save its headers on the connection.

    :param Any backend_response: Offer replacement response to check and decode.
    :keyword Any client_connection: Connection whose last response headers are updated.
    :return: Replaced offer properties with response headers.
    :rtype: ~azure.cosmos.CosmosDict
    """
    return process_backend_response(
        backend_response,
        client_connection=client_connection,
        response_hook=None,
    )
