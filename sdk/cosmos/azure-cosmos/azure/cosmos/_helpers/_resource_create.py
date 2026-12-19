# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Read or create a resource using one shared deadline."""

import asyncio  # pylint: disable=do-not-import-asyncio
import time

from .._base import _set_throughput_options
from .._backend._resource_request import budget, prepare, resource_options
from .._backend.item_client import _remaining
from ..exceptions import CosmosResourceExistsError, CosmosResourceNotFoundError
from ..http_constants import SubStatusCodes


def _delay(error, count, deadline, container):
    if not container or count >= 9 or error.sub_status != SubStatusCodes.CONTAINER_CREATE_IN_PROGRESS:
        raise error
    remaining = _remaining(deadline)
    delay = min(0.1 * 2**count, 1)
    return min(delay, remaining) if remaining is not None else delay


def _options(proxy, kwargs, throughput):
    _, deadline = budget(proxy.client_connection, kwargs)
    kwargs["_resource_deadline"] = deadline
    container = hasattr(proxy, "container_link")
    op = "create_container" if container else "create_database"
    link = proxy.container_link.rsplit("/colls/", 1)[0] if container else ""
    working = dict(kwargs)
    options = resource_options(working)
    _set_throughput_options(throughput, options)
    prepare(proxy.client_connection, op, link, {"id": proxy.id}, options, working)
    read = dict(kwargs)
    read.pop("offer_enable_ru_per_minute_throughput", None)
    read.pop("disable_ru_per_minute_usage", None)
    return deadline, read


def _finish(proxy, properties, return_properties):
    return (proxy, properties) if return_properties else proxy


def create_if_absent(proxy, create, kwargs, return_properties, throughput):
    deadline, read = _options(proxy, kwargs, throughput)
    return _create(proxy, create, read, deadline, return_properties)


def _create(proxy, create, read, deadline, return_properties):
    try:
        properties = proxy._read(**read)  # pylint: disable=protected-access
    except CosmosResourceNotFoundError:
        try:
            proxy, properties = create()
        except CosmosResourceExistsError:
            count = 0
            while True:
                try:
                    properties = proxy._read(**read)  # pylint: disable=protected-access
                    break
                except CosmosResourceNotFoundError as error:
                    time.sleep(_delay(error, count, deadline, hasattr(proxy, "container_link")))
                    count += 1
    return _finish(proxy, properties, return_properties)


async def create_if_absent_async(proxy, create, kwargs, return_properties, throughput):
    deadline, read = _options(proxy, kwargs, throughput)
    return await _create_async(proxy, create, read, deadline, return_properties)


async def _create_async(proxy, create, read, deadline, return_properties):
    try:
        properties = await proxy._read(**read)  # pylint: disable=protected-access
    except CosmosResourceNotFoundError:
        try:
            proxy, properties = await create()
        except CosmosResourceExistsError:
            count = 0
            while True:
                try:
                    properties = await proxy._read(**read)  # pylint: disable=protected-access
                    break
                except CosmosResourceNotFoundError as error:
                    await asyncio.sleep(_delay(error, count, deadline, hasattr(proxy, "container_link")))
                    count += 1
    return _finish(proxy, properties, return_properties)
