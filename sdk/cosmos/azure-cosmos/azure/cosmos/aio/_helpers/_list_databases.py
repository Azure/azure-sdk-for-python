# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""List or query databases asynchronously."""
from typing import Any

from azure.core.async_paging import AsyncItemPaged

from ..._helpers._list_databases import ListDatabasesConfig, QueryDatabasesConfig
from ._metadata_feed import AsyncMetadataFeedPageIterator


def list_databases(client: Any, kwargs: dict[str, Any]) -> AsyncItemPaged[dict[str, Any]]:
    """Return an async pager over every database in the account.

    :param client: The async CosmosClient.
    :type client: ~azure.cosmos.aio.CosmosClient
    :param dict[str, Any] kwargs: The call keywords.
    :return: The databases as dicts.
    :rtype: AsyncItemPaged[dict[str, Any]]
    """
    return AsyncItemPaged(ListDatabasesConfig(client, kwargs), page_iterator_class=AsyncMetadataFeedPageIterator)


def query_databases(client: Any, query: Any, parameters: Any, kwargs: dict[str, Any]) -> AsyncItemPaged[Any]:
    """Return an async pager over the results of a query on the account's databases.

    :param client: The async CosmosClient.
    :type client: ~azure.cosmos.aio.CosmosClient
    :param query: The query text, or a dict with "query" and optional "parameters".
    :type query: str or dict
    :param parameters: Optional query parameters.
    :type parameters: list[dict[str, Any]] or None
    :param dict[str, Any] kwargs: The call keywords.
    :return: The query results.
    :rtype: AsyncItemPaged[Any]
    """
    return AsyncItemPaged(
        QueryDatabasesConfig(client, query, parameters, kwargs), page_iterator_class=AsyncMetadataFeedPageIterator,
    )
