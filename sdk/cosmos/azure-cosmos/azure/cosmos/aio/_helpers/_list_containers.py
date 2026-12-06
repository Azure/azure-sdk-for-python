# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""List or query containers asynchronously."""
from typing import Any

from azure.core.async_paging import AsyncItemPaged

from ..._helpers._list_containers import ListContainersConfig, QueryContainersConfig
from ._metadata_feed import AsyncMetadataFeedPageIterator


def list_containers(proxy: Any, kwargs: dict[str, Any]) -> AsyncItemPaged[dict[str, Any]]:
    """Return an async pager over every container in the database.

    :param proxy: The async DatabaseProxy.
    :type proxy: ~azure.cosmos.aio.DatabaseProxy
    :param dict[str, Any] kwargs: The call keywords.
    :return: The containers as dicts.
    :rtype: AsyncItemPaged[dict[str, Any]]
    """
    config = ListContainersConfig(proxy, kwargs)
    pager: AsyncItemPaged[dict[str, Any]] = AsyncItemPaged(config, page_iterator_class=AsyncMetadataFeedPageIterator)
    config.bind_pager(pager)
    return pager


def query_containers(proxy: Any, query: Any, parameters: Any, kwargs: dict[str, Any]) -> AsyncItemPaged[Any]:
    """Return an async pager over the results of a query on the database's containers.

    :param proxy: The async DatabaseProxy.
    :type proxy: ~azure.cosmos.aio.DatabaseProxy
    :param query: The query text, or a dict with "query" and optional "parameters".
    :type query: str or dict
    :param parameters: Optional query parameters.
    :type parameters: list[dict[str, Any]] or None
    :param dict[str, Any] kwargs: The call keywords.
    :return: The query results.
    :rtype: AsyncItemPaged[Any]
    """
    config = QueryContainersConfig(proxy, query, parameters, kwargs)
    pager: AsyncItemPaged[Any] = AsyncItemPaged(config, page_iterator_class=AsyncMetadataFeedPageIterator)
    config.bind_pager(pager)
    return pager
