# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Read items by ID and partition key asynchronously and return matches in request order."""

from __future__ import annotations

from typing import Any, Optional

from ..._cosmos_responses import CosmosList
from ..._helpers._client_context import CosmosClientContext
from ..._helpers._read_many import ReadManyRequest
from ..._operation_deadline import run_with_deadline
from .._backend.cosmos_adapter import AsyncCosmosAdapter


async def _fetch_page(request: ReadManyRequest[AsyncCosmosAdapter]) -> bool:
    """Fetch and add one page; look up the container first if this is the first page.

    :param ReadManyRequest request: The read_items call in progress.
    :return: True when another page should be fetched.
    :rtype: bool
    """
    if request.cursor is None:
        # Resolve the container before the first page, so a lookup failure is logged and traced.
        metadata = await run_with_deadline(
            lambda: request.adapter.get_container_metadata(
                request.container_link, deadline=request.deadline, op="read_items"
            ),
            request.deadline,
        )
        request.initialize(metadata)
    pages = request.adapter.execute_pages(request.prepared(), deadline=request.deadline)
    try:
        page = await run_with_deadline(pages.__anext__, request.deadline)
    except StopAsyncIteration as error:
        raise RuntimeError("read_items ended before the expected page was returned.") from error
    finally:
        close = getattr(pages, "aclose", None)
        if close is not None:
            await close()
    return request.consume(page)


async def read_items(
    context: Optional[CosmosClientContext[AsyncCosmosAdapter]],
    container_link: str,
    items: Any,
    kwargs: dict[str, Any],
) -> CosmosList:
    """Read many items by (id, partition key) and return them in request order.

    :param context: The client context of the container, or None for a hand-built container.
    :type context: CosmosClientContext or None
    :param str container_link: Link of the container to read from.
    :param Any items: Sequence of (id, partition key) pairs.
    :param dict[str, Any] kwargs: The caller's read_items keywords.
    :return: The items found, in request order; missing items are left out.
    :rtype: ~azure.cosmos.CosmosList
    """
    if context is None:
        raise RuntimeError("read_items requires a container client created from a CosmosClient.")
    request = ReadManyRequest(context, container_link, items, kwargs)
    try:
        if request.items:
            while await _fetch_page(request):
                pass
        return request.finish()
    finally:
        request.cursor = None
