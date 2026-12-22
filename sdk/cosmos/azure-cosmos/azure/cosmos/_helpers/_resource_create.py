# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Read or create a resource using one shared deadline."""

import asyncio  # pylint: disable=do-not-import-asyncio
import time
from collections.abc import Mapping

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


def partition_key_paths(partition_key):
    """Check a container's partition key and return its paths.

    :param partition_key: The partition key the app passed, or None.
    :type partition_key: ~azure.cosmos.PartitionKey or None
    :return: The partition key paths as a list, or None when no partition key was given.
    :rtype: list[str] or None
    :raises TypeError: The partition key isn't a PartitionKey object.
    :raises ValueError: The partition key doesn't list any paths.
    """
    if partition_key is None:
        return None
    example = 'For example, use PartitionKey(path="/customerId").'
    if not isinstance(partition_key, Mapping):
        raise TypeError(f"partition_key must be a PartitionKey object. {example}")
    paths = partition_key.get("paths")
    if (not isinstance(paths, (list, tuple)) or not paths
            or not all(isinstance(path, str) for path in paths)):
        raise ValueError(f"partition_key must list at least one path. {example}")
    return list(paths)


def _options(proxy, kwargs, throughput, partition_key):
    container = hasattr(proxy, "container_link")
    if container and partition_key is None:
        raise TypeError('partition_key cannot be None. For example, use PartitionKey(path="/customerId").')
    partition_key_paths(partition_key)
    _, deadline = budget(proxy.client_connection, kwargs)
    kwargs["_resource_deadline"] = deadline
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


def _finish(proxy, properties, return_properties, partition_key):
    requested = partition_key_paths(partition_key)
    if requested is not None and properties:
        actual = properties.get("partitionKey", {}).get("paths", [])
        if actual != requested:
            raise ValueError(
                f"Container '{proxy.id}' uses partition key {', '.join(actual) or '(none)'}, "
                f"but you requested {', '.join(requested)}. The existing container hasn't been changed."
            )
    return (proxy, properties) if return_properties else proxy


def create_if_absent(proxy, create, kwargs, return_properties, throughput, *, partition_key=None):
    deadline, read = _options(proxy, kwargs, throughput, partition_key)
    try:
        properties = proxy._read(**read)  # pylint: disable=protected-access
    except CosmosResourceNotFoundError:
        try:
            return create()
        except CosmosResourceExistsError:
            count = 0
            while True:
                try:
                    properties = proxy._read(**read)  # pylint: disable=protected-access
                    break
                except CosmosResourceNotFoundError as error:
                    time.sleep(_delay(error, count, deadline, hasattr(proxy, "container_link")))
                    count += 1
    return _finish(proxy, properties, return_properties, partition_key)


async def create_if_absent_async(proxy, create, kwargs, return_properties, throughput, *, partition_key=None):
    deadline, read = _options(proxy, kwargs, throughput, partition_key)
    try:
        properties = await proxy._read(**read)  # pylint: disable=protected-access
    except CosmosResourceNotFoundError:
        try:
            return await create()
        except CosmosResourceExistsError:
            count = 0
            while True:
                try:
                    properties = await proxy._read(**read)  # pylint: disable=protected-access
                    break
                except CosmosResourceNotFoundError as error:
                    await asyncio.sleep(_delay(error, count, deadline, hasattr(proxy, "container_link")))
                    count += 1
    return _finish(proxy, properties, return_properties, partition_key)
