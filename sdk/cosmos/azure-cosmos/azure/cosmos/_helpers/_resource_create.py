# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Read or create a resource using one shared deadline and one success callback."""

import asyncio  # pylint: disable=do-not-import-asyncio
from copy import deepcopy
import time
from typing import Any

from .._base import _set_throughput_options
from .._backend._resource_request import budget, notify, prepare, resource_options, ResourceLog, validate_hook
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
    validate_hook(kwargs.get("response_hook"))
    hook = kwargs.pop("response_hook", None)
    _, deadline = budget(proxy.client_connection, kwargs)
    kwargs["_resource_deadline"] = deadline
    container = hasattr(proxy, "container_link")
    op = "create_container" if container else "create_database"
    link = proxy.container_link.rsplit("/colls/", 1)[0] if container else ""
    log = ResourceLog(proxy.client_connection, kwargs, op + "_if_not_exists")
    kwargs["_resource_log"] = log
    working = dict(kwargs)
    options = resource_options(working)
    _set_throughput_options(throughput, options)
    prepare(proxy.client_connection, op, link, {"id": proxy.id}, options, working)
    read = dict(kwargs)
    for key in ("request_options", "feed_options"):
        if key in read:
            read[key] = {k: v for k, v in (read[key] or {}).items() if k not in (
                "offerThroughput", "autoUpgradePolicy", "offerType", "offerEnableRUPerMinuteThroughput",
                "disableRUPerMinuteUsage",
            )}
    return hook, deadline, read, log


def _finish(proxy, properties, hook, return_properties):
    notify(hook, properties.get_response_headers(), deepcopy(properties))
    return (proxy, properties) if return_properties else proxy


def create_if_absent(proxy, create, kwargs, return_properties, throughput):
    hook, deadline, read, log = _options(proxy, kwargs, throughput)
    with log:
        return _create(proxy, create, read, hook, deadline, return_properties)


def _create(proxy, create, read, hook, deadline, return_properties):
    try:
        properties = proxy.read(**read)
    except CosmosResourceNotFoundError:
        try:
            created = []
            result = create(lambda _, properties: created.append(properties))
            if return_properties:
                proxy, properties = result
            else:
                proxy, properties = result, created[0]
        except CosmosResourceExistsError:
            count = 0
            while True:
                try:
                    properties = proxy.read(**read)
                    break
                except CosmosResourceNotFoundError as error:
                    time.sleep(_delay(error, count, deadline, hasattr(proxy, "container_link")))
                    count += 1
    return _finish(proxy, properties, hook, return_properties)


async def create_if_absent_async(proxy, create, kwargs, return_properties, throughput):
    hook, deadline, read, log = _options(proxy, kwargs, throughput)
    with log:
        return await _create_async(proxy, create, read, hook, deadline, return_properties)


async def _create_async(proxy, create, read, hook, deadline, return_properties):
    try:
        properties = await proxy.read(**read)
    except CosmosResourceNotFoundError:
        try:
            created = []
            result = await create(lambda _, properties: created.append(properties))
            if return_properties:
                proxy, properties = result
            else:
                proxy, properties = result, created[0]
        except CosmosResourceExistsError:
            count = 0
            while True:
                try:
                    properties = await proxy.read(**read)
                    break
                except CosmosResourceNotFoundError as error:
                    await asyncio.sleep(_delay(error, count, deadline, hasattr(proxy, "container_link")))
                    count += 1
    return _finish(proxy, properties, hook, return_properties)


def parse_container_create_args(
    args: tuple[Any, ...],
    kwargs: dict[str, Any],
    *,
    method_name: str = "create_container",
    target_parameter: str = "id",
) -> tuple[Any, Any]:
    """Return the container target and partition key.

    Callers may pass both by position or by keyword. The errors match the ones
    Python raises for a normal function: too many positional arguments, a value
    given twice, or a missing argument.

    :param tuple args: Positional target and partition key supplied by the caller.
    :param dict kwargs: Keyword arguments; bound required arguments are removed.
    :keyword str method_name: Operation name used in argument errors.
    :keyword str target_parameter: Name of the required container target argument.
    :return: The container target and partition key.
    :rtype: tuple
    """
    required = (target_parameter, "partition_key")
    if len(args) > len(required):
        raise TypeError(
            "Unexpected positional parameters for {}(): only '{}' and "
            "'partition_key' may be positional; pass optional settings by keyword.".format(
                method_name, target_parameter
            )
        )
    for name in required[:len(args)]:
        if name in kwargs:
            raise TypeError("{}() got multiple values for argument '{}'".format(method_name, name))
    for name in required[len(args):]:
        if name not in kwargs:
            raise TypeError("{}() missing required argument: '{}'".format(method_name, name))
    return (
        args[0] if args else kwargs.pop(target_parameter),
        args[1] if len(args) > 1 else kwargs.pop("partition_key"),
    )
