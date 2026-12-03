# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Read and replace a container's throughput offer.

One deadline covers the metadata read, offer lookup and optional replacement.
If the lookup finds no offer or reports a stale container, refresh the
metadata once. Retry the lookup only if the container's resource ID changed.
An empty result raises CosmosResourceNotFoundError with substatus 10004.
"""

from __future__ import annotations

from copy import deepcopy
from functools import partial
import time
from typing import Any, Awaitable, Callable, Mapping, Optional, Union

from azure.cosmos._backend.capabilities import GET_CONTAINER_THROUGHPUT, OperationRouting, REPLACE_THROUGHPUT

from ._client_context import CosmosClientContext
from .._base import _replace_throughput
from .. import exceptions
from ..exceptions import _container_recreate_exception
from ..http_constants import HttpHeaders, StatusCodes, SubStatusCodes
from .._constants import _Constants as Constants
from .._cosmos_responses import CosmosDict, CosmosList
from ..offer import ThroughputProperties
from .._operation_deadline import remaining_timeout, run_with_deadline
from ._response_parse import validate_response_hook_is_synchronous
from ._throughput_requests import (
    are_throughput_options_supported,
    process_get_throughput_response,
    process_replace_throughput_response,
    build_get_throughput_from_context,
    build_replace_throughput_from_context,
)
from ._throughput_setup import gather_throughput_call_inputs, offer_query
from ._throughput_read import prepare_throughput_kwargs, finish_read, read_routing
from ._throughput_replace import finish_replacement, replace_routing, validate_replacement_throughput


def _require_container_offers(
    offers: list[dict[str, Any]], properties: Mapping[str, Any],
) -> None:
    """Raise CosmosResourceNotFoundError with sub-status 10004 when no offer was found.

    :param list[dict] offers: Offers found for the container.
    :param Mapping[str, Any] properties: Container properties; the self-link is named in the message.
    :return: None.
    :rtype: None
    """
    if not offers:
        raise exceptions.CosmosResourceNotFoundError(
            status_code=StatusCodes.NOT_FOUND,
            message="Could not find ThroughputProperties for container " + properties["_self"],
            # The public error needs the SDK's internal response adapter to retain its substatus.
            response=exceptions._InternalCosmosException(  # pylint: disable=protected-access
                status_code=StatusCodes.NOT_FOUND,
                headers={HttpHeaders.SubStatus: SubStatusCodes.THROUGHPUT_OFFER_NOT_FOUND},
            ),
        )


def _read_container_offers(
    *,
    client_context: CosmosClientContext,
    container_link: str,
    backend: Any,
    options: dict[str, Any],
    routing: OperationRouting,
    get_properties: Callable[..., Mapping[str, Any]],
    refresh_properties: Callable[..., Mapping[str, Any]],
    deadline: Optional[float],
) -> CosmosList:
    """Find the container's offer, reading the container again once if needed.

    Retry the offer lookup only if refreshing the container returns a different resource ID.

    :keyword client_context: The owning client's context.
    :keyword container_link: Name-based container address.
    :keyword backend: The client's backend.
    :keyword options: Internal request options; the current container resource ID is set on them.
    :keyword routing: Routing for the offer query, already checked.
    :keyword get_properties: Read the container properties (cached if available).
    :keyword refresh_properties: Read the container again from the service.
    :keyword deadline: Deadline of the whole call (time.monotonic), or None.
    :returns: Nonempty offers for the current container.
    :rtype: list[dict[str, Any]]
    """
    remaining_timeout(deadline)
    properties = get_properties() if deadline is None else get_properties(deadline=deadline)
    remaining_timeout(deadline)
    offers: CosmosList
    for attempt in range(2):
        query_spec = offer_query(properties["_self"])
        options[Constants.ContainerRID] = properties["_rid"]
        recovery_error = None
        try:
            offers = backend.run_operation(
                build_request=lambda query_spec=query_spec: build_get_throughput_from_context(
                    client_context=client_context,
                    resource_link=container_link,
                    offer_query=query_spec,
                    options=options,
                ),
                routing=routing,
                process_response=lambda response: process_get_throughput_response(
                    response, client_context=client_context
                ),
                deadline=deadline,
            )
        except exceptions.CosmosHttpResponseError as error:
            if attempt or not _container_recreate_exception(error):
                raise
            recovery_error = error
        else:
            remaining_timeout(deadline)
            if offers or attempt:
                break
        # The offer query does not tell the SDK that the container was created
        # again, so read the container again to get its current resource ID.
        remaining_timeout(deadline)
        refreshed = refresh_properties() if deadline is None else refresh_properties(deadline=deadline)
        remaining_timeout(deadline)
        if refreshed["_rid"] == properties["_rid"]:
            if recovery_error is not None:
                raise recovery_error
            break
        properties = refreshed

    _require_container_offers(offers, properties)
    return offers


async def _read_container_offers_async(
    *,
    client_context: CosmosClientContext,
    container_link: str,
    backend: Any,
    options: dict[str, Any],
    routing: OperationRouting,
    get_properties: Callable[..., Awaitable[Mapping[str, Any]]],
    refresh_properties: Callable[..., Awaitable[Mapping[str, Any]]],
    deadline: Optional[float],
) -> CosmosList:
    """Find the container's offer for the async client, reading the container again once if needed.

    Retry the offer lookup only if refreshing the container returns a different resource ID.

    :keyword client_context: The owning client's context.
    :keyword container_link: Name-based container address.
    :keyword backend: The client's async backend.
    :keyword options: Internal request options; the current container resource ID is set on them.
    :keyword routing: Routing for the offer query, already checked.
    :keyword get_properties: Read the container properties (cached if available).
    :keyword refresh_properties: Read the container again from the service.
    :keyword deadline: Deadline of the whole call (time.monotonic), or None.
    :returns: Nonempty offers for the current container.
    :rtype: list[dict[str, Any]]
    """
    remaining_timeout(deadline)
    properties = await run_with_deadline(
        lambda: get_properties() if deadline is None else get_properties(deadline=deadline), deadline,
    )
    remaining_timeout(deadline)

    async def query_offers(query_spec: dict[str, Any]) -> CosmosList:
        return await backend.run_operation(
            build_request=lambda: build_get_throughput_from_context(
                client_context=client_context,
                resource_link=container_link,
                offer_query=query_spec,
                options=options,
            ),
            routing=routing,
            process_response=lambda response: process_get_throughput_response(
                response, client_context=client_context
            ),
            deadline=deadline,
        )

    offers: CosmosList
    for attempt in range(2):
        query_spec = offer_query(properties["_self"])
        options[Constants.ContainerRID] = properties["_rid"]
        recovery_error = None
        try:
            offers = await run_with_deadline(
                partial(query_offers, query_spec),
                deadline,
            )
        except exceptions.CosmosHttpResponseError as error:
            if attempt or not _container_recreate_exception(error):
                raise
            recovery_error = error
        else:
            remaining_timeout(deadline)
            if offers or attempt:
                break
        remaining_timeout(deadline)
        refreshed = await run_with_deadline(
            lambda: refresh_properties() if deadline is None else refresh_properties(deadline=deadline), deadline,
        )
        remaining_timeout(deadline)
        if refreshed["_rid"] == properties["_rid"]:
            if recovery_error is not None:
                raise recovery_error
            break
        properties = refreshed

    _require_container_offers(offers, properties)
    return offers


def get_container_throughput(
    *,
    client_context: CosmosClientContext,
    container_link: str,
    get_properties: Callable[..., Mapping[str, Any]],
    refresh_properties: Callable[..., Mapping[str, Any]],
    response_hook: Optional[Callable[[Mapping[str, Any], list[dict[str, Any]]], None]],
    kwargs: Mapping[str, Any],
) -> ThroughputProperties:
    """Return the throughput of a container.

    :keyword CosmosClientContext client_context: The owning client's context.
    :keyword str container_link: Name-based container resource link.
    :keyword callable get_properties: Metadata reader accepting an optional deadline.
    :keyword callable refresh_properties: Metadata refresher invoked after a stale container identity.
    :keyword callable or None response_hook: Synchronous callback receiving headers and copied offer records.
    :keyword Mapping[str, Any] kwargs: Call options used to establish the deadline and prepare requests.
    :return: The container's dedicated throughput settings.
    :rtype: ~azure.cosmos.ThroughputProperties
    """
    started = time.monotonic()
    kwargs = prepare_throughput_kwargs(kwargs, response_hook)
    backend, options, leftover_kwargs = gather_throughput_call_inputs(client_context, kwargs)
    routing = read_routing(
        options,
        supported=are_throughput_options_supported(
            options=options, kwargs=leftover_kwargs,
        ),
        capability=GET_CONTAINER_THROUGHPUT,
    )
    timeout = options.get("timeout")
    deadline = None if timeout is None else started + float(timeout)
    offers = _read_container_offers(
        client_context=client_context, container_link=container_link,
        backend=backend, options=options, routing=routing,
        get_properties=get_properties, refresh_properties=refresh_properties,
        deadline=deadline,
    )
    remaining_timeout(deadline)
    return finish_read(offers, response_hook)


async def get_container_throughput_async(
    *,
    client_context: CosmosClientContext,
    container_link: str,
    get_properties: Callable[..., Awaitable[Mapping[str, Any]]],
    refresh_properties: Callable[..., Awaitable[Mapping[str, Any]]],
    response_hook: Optional[Callable[[Mapping[str, Any], list[dict[str, Any]]], None]],
    kwargs: Mapping[str, Any],
) -> ThroughputProperties:
    """Return the throughput of a container, for the async client.

    :keyword CosmosClientContext client_context: The owning client's context.
    :keyword str container_link: Name-based container resource link.
    :keyword callable get_properties: Async metadata reader accepting an optional deadline.
    :keyword callable refresh_properties: Async metadata refresher invoked after a stale container identity.
    :keyword callable or None response_hook: Synchronous callback receiving headers and copied offer records.
    :keyword Mapping[str, Any] kwargs: Call options used to establish the deadline and prepare requests.
    :return: The container's dedicated throughput settings.
    :rtype: ~azure.cosmos.ThroughputProperties
    """
    started = time.monotonic()
    kwargs = prepare_throughput_kwargs(kwargs, response_hook)
    backend, options, leftover_kwargs = gather_throughput_call_inputs(client_context, kwargs)
    routing = read_routing(
        options,
        supported=are_throughput_options_supported(
            options=options, kwargs=leftover_kwargs,
        ),
        capability=GET_CONTAINER_THROUGHPUT,
    )
    timeout = options.get("timeout")
    deadline = None if timeout is None else started + float(timeout)
    offers = await _read_container_offers_async(
        client_context=client_context, container_link=container_link,
        backend=backend, options=options, routing=routing,
        get_properties=get_properties, refresh_properties=refresh_properties,
        deadline=deadline,
    )
    remaining_timeout(deadline)
    return finish_read(offers, response_hook)


def replace_container_throughput(
    *,
    client_context: CosmosClientContext,
    container_link: str,
    get_properties: Callable[..., Mapping[str, Any]],
    refresh_properties: Callable[..., Mapping[str, Any]],
    throughput: Union[int, ThroughputProperties],
    response_hook: Optional[Callable[[Mapping[str, Any], CosmosDict], None]],
    kwargs: Mapping[str, Any],
) -> ThroughputProperties:
    """Replace the throughput of a container and return the new settings.

    Find the current offer, set the new throughput on a copy, and write the copy back.

    :keyword CosmosClientContext client_context: The owning client's context.
    :keyword str container_link: Name-based container resource link.
    :keyword callable get_properties: Metadata reader accepting an optional deadline.
    :keyword callable refresh_properties: Metadata refresher invoked after a stale container identity.
    :keyword int or azure.cosmos.ThroughputProperties throughput: Replacement manual or autoscale settings.
    :keyword callable or None response_hook: Synchronous callback receiving copied headers and replaced offer.
    :keyword Mapping[str, Any] kwargs: Call options used to establish the shared workflow deadline.
    :return: The replaced container throughput settings.
    :rtype: ~azure.cosmos.ThroughputProperties
    """
    started = time.monotonic()
    validate_replacement_throughput(throughput)
    validate_response_hook_is_synchronous(response_hook, "ContainerProxy.replace_throughput")
    kwargs = prepare_throughput_kwargs(kwargs, response_hook)
    backend, options, leftover_kwargs = gather_throughput_call_inputs(client_context, kwargs)
    supported = are_throughput_options_supported(
        options=options,
        kwargs=leftover_kwargs,
    )
    routing = read_routing(
        options, supported=supported, capability=REPLACE_THROUGHPUT,
    )
    timeout = options.get("timeout")
    deadline = None if timeout is None else started + float(timeout)
    offers = _read_container_offers(
        client_context=client_context, container_link=container_link,
        backend=backend, options=options, routing=routing,
        get_properties=get_properties, refresh_properties=refresh_properties,
        deadline=deadline,
    )
    remaining_timeout(deadline)
    new_offer = deepcopy(offers[0])
    _replace_throughput(throughput=throughput, new_throughput_properties=new_offer)
    updated_offer = backend.run_operation(
        build_request=lambda: build_replace_throughput_from_context(
            client_context=client_context,
            resource_link=container_link,
            offer=new_offer,
            options=options,
        ),
        routing=replace_routing(routing),
        process_response=lambda response: process_replace_throughput_response(
            response, client_context=client_context
        ),
        deadline=deadline,
    )
    remaining_timeout(deadline)
    return finish_replacement(updated_offer, response_hook)


async def replace_container_throughput_async(
    *,
    client_context: CosmosClientContext,
    container_link: str,
    get_properties: Callable[..., Awaitable[Mapping[str, Any]]],
    refresh_properties: Callable[..., Awaitable[Mapping[str, Any]]],
    throughput: Union[int, ThroughputProperties],
    response_hook: Optional[Callable[[Mapping[str, Any], CosmosDict], None]],
    kwargs: Mapping[str, Any],
) -> ThroughputProperties:
    """Replace the throughput of a container, for the async client.

    Find the current offer, set the new throughput on a copy, and write the copy back.

    :keyword CosmosClientContext client_context: The owning client's context.
    :keyword str container_link: Name-based container resource link.
    :keyword callable get_properties: Async metadata reader accepting an optional deadline.
    :keyword callable refresh_properties: Async metadata refresher invoked after a stale container identity.
    :keyword int or azure.cosmos.ThroughputProperties throughput: Replacement manual or autoscale settings.
    :keyword callable or None response_hook: Synchronous callback receiving copied headers and replaced offer.
    :keyword Mapping[str, Any] kwargs: Call options used to establish the shared workflow deadline.
    :return: The replaced container throughput settings.
    :rtype: ~azure.cosmos.ThroughputProperties
    """
    started = time.monotonic()
    validate_replacement_throughput(throughput)
    validate_response_hook_is_synchronous(response_hook, "ContainerProxy.replace_throughput")
    kwargs = prepare_throughput_kwargs(kwargs, response_hook)
    backend, options, leftover_kwargs = gather_throughput_call_inputs(client_context, kwargs)
    supported = are_throughput_options_supported(
        options=options,
        kwargs=leftover_kwargs,
    )
    routing = read_routing(
        options, supported=supported, capability=REPLACE_THROUGHPUT,
    )
    timeout = options.get("timeout")
    deadline = None if timeout is None else started + float(timeout)
    offers = await _read_container_offers_async(
        client_context=client_context, container_link=container_link,
        backend=backend, options=options, routing=routing,
        get_properties=get_properties, refresh_properties=refresh_properties,
        deadline=deadline,
    )
    remaining_timeout(deadline)
    new_offer = deepcopy(offers[0])
    _replace_throughput(throughput=throughput, new_throughput_properties=new_offer)

    updated_offer = await run_with_deadline(
        lambda: backend.run_operation(
            build_request=lambda: build_replace_throughput_from_context(
                client_context=client_context,
                resource_link=container_link,
                offer=new_offer,
                options=options,
            ),
            routing=replace_routing(routing),
            process_response=lambda response: process_replace_throughput_response(
                response, client_context=client_context
            ),
            deadline=deadline,
        ),
        deadline,
    )
    remaining_timeout(deadline)
    return finish_replacement(updated_offer, response_hook)
