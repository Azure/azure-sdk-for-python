# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""read_items fetches the requested items page by page and never runs them as a SQL query."""

import asyncio
from dataclasses import FrozenInstanceError

import pytest

from azure.cosmos._backend._binding_conversions import build_binding_request_from_page
from azure.cosmos._backend.contracts import PreparedPageRequest, ReadManyItem
from azure.cosmos._backend.operations import get_page_binding_function_name
from azure.cosmos._backend.partition_key_input import BindingPartitionKey
from ._helpers import make_proxy


def test_read_items_uses_only_the_paged_read_call():
    """read_items has a page-by-page read call and no query call."""
    assert get_page_binding_function_name("read_items", uses_cursor=True) == "fetch_page_with_cursor"
    assert get_page_binding_function_name("read_items", uses_cursor=False) is None


def test_typed_selection_is_immutable_and_not_a_sql_query():
    """The requested items are kept as a fixed list of ids and partition keys, not as a query body."""
    item = ReadManyItem("a", BindingPartitionKey("components", ("tenant", None, Ellipsis)))
    page = PreparedPageRequest("read_items", "dbs/d/colls/c", read_many_items=(item,))
    request = build_binding_request_from_page(page)
    assert request.read_many_items == (item,)
    assert request.body_bytes == b"" and request.query_scope is None
    with pytest.raises(FrozenInstanceError):
        item.item_id = "other"
    with pytest.raises(TypeError):
        PreparedPageRequest("read_items", "dbs/d/colls/c", read_many_items=[item])


@pytest.mark.parametrize("asynchronous", [False, True])
def test_read_items_without_client_context_raises(asynchronous):
    """read_items on a container not created from a CosmosClient raises RuntimeError and sends nothing."""
    proxy, adapter = make_proxy(asynchronous)
    proxy._client_context = None
    message = "read_items requires a container client created from a CosmosClient"
    with pytest.raises(RuntimeError, match=message) as caught:
        result = proxy.read_items([("a", "p")])
        if asynchronous:
            asyncio.run(result)
    assert type(caught.value) is RuntimeError
    adapter.get_container_metadata.assert_not_called()
    assert not adapter.calls
