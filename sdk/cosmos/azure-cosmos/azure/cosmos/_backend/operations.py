# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Map operation names to Rust functions.

Page operations select a function by cursor mode. A request without a cursor may still carry a
continuation token.
"""

from __future__ import annotations

# Operation names stored in PreparedRequest.op and PreparedPageRequest.op.
OP_CREATE_DATABASE = "create_database"
OP_CREATE_CONTAINER = "create_container"
OP_READ_CONTAINER = "read_container"
OP_CREATE_ITEM = "create_item"
OP_DELETE_DATABASE = "delete_database"
OP_DELETE_CONTAINER = "delete_container"
OP_REPLACE_CONTAINER = "replace_container"
OP_DELETE_ITEM = "delete_item"
OP_DELETE_PARTITION = "delete_all_items_by_partition_key"
OP_READ_DATABASE = "read_database"
OP_READ_ITEM = "read_item"
OP_READ_ITEMS = "read_items"
OP_UPSERT_ITEM = "upsert_item"
OP_REPLACE_ITEM = "replace_item"
OP_PATCH_ITEM = "patch_item"
OP_EXECUTE_ITEM_BATCH = "execute_item_batch"
OP_QUERY_ITEMS = "query_items"
OP_QUERY_DATABASES = "query_databases"
OP_LIST_CONTAINERS = "list_containers"
OP_QUERY_CONTAINERS = "query_containers"
OP_READ_ALL_ITEMS = "read_all_items"
OP_QUERY_ITEMS_CHANGE_FEED = "query_items_change_feed"
OP_LIST_DATABASES = "list_databases"
OP_READ_FEED_RANGES = "read_feed_ranges"
OP_FEED_RANGE_FROM_PARTITION_KEY = "feed_range_from_partition_key"
OP_IS_FEED_RANGE_SUBSET = "is_feed_range_subset"
OP_GET_THROUGHPUT = "get_throughput"
OP_REPLACE_THROUGHPUT = "replace_throughput"


# ``PreparedRequest.op`` -> azure.cosmos._rust function name. Shared by the sync
# and async clients, so a new operation is added in one place.
#
# Feeds (queries, read all, read items, change feed, list and query databases
# and containers) are not here. They are in the page tables below and run
# through ``execute_pages``, never through ``execute``.
OP_TO_BINDING_FUNCTION_NAME = {
    OP_CREATE_DATABASE: "create_database",
    OP_READ_DATABASE: "read_database",
    OP_DELETE_DATABASE: "delete_database",
    OP_CREATE_CONTAINER: "create_container",
    OP_READ_CONTAINER: "read_container",
    OP_DELETE_CONTAINER: "delete_container",
    OP_REPLACE_CONTAINER: "replace_container",
    OP_CREATE_ITEM: "create_item",
    OP_UPSERT_ITEM: "upsert_item",
    OP_REPLACE_ITEM: "replace_item",
    OP_DELETE_ITEM: "delete_item",
    OP_DELETE_PARTITION: "delete_all_items_by_partition_key",
    OP_READ_ITEM: "read_item",
    OP_PATCH_ITEM: "patch_item",
    OP_EXECUTE_ITEM_BATCH: "execute_item_batch",
    OP_READ_FEED_RANGES: "read_feed_ranges",
    OP_FEED_RANGE_FROM_PARTITION_KEY: "feed_range_from_partition_key",
    # Checks locally whether one feed range is inside another. Sends no request.
    OP_IS_FEED_RANGE_SUBSET: "is_feed_range_subset",
    # The public ``get_throughput`` and ``replace_throughput`` calls.
    OP_GET_THROUGHPUT: "get_throughput",
    OP_REPLACE_THROUGHPUT: "replace_throughput",
}


# Stateless page requests use this table even when they carry a continuation
# token. Requests with a feed cursor use the retained-paging table below.
STATELESS_PAGE_BINDING_FUNCTION_NAMES = {
    OP_LIST_DATABASES: "list_databases",
    OP_QUERY_DATABASES: "query_databases",
    OP_LIST_CONTAINERS: "list_containers",
    OP_QUERY_CONTAINERS: "query_containers",
}

RETAINED_PAGE_BINDING_FUNCTION_NAMES = {
    OP_READ_ITEMS: "fetch_page_with_cursor",
    OP_READ_ALL_ITEMS: "fetch_page_with_cursor",
    OP_QUERY_ITEMS: "fetch_page_with_cursor",
    OP_QUERY_ITEMS_CHANGE_FEED: "fetch_page_with_cursor",
}


def get_page_binding_function_name(op: str, *, uses_cursor: bool) -> str | None:
    """Return the Rust page function name, or None for an unsupported operation and cursor mode.

    :param op: Prepared page operation name.
    :type op: str
    :keyword uses_cursor: Whether the caller keeps a feed cursor.
    :paramtype uses_cursor: bool
    :return: Function name, or None for an unsupported operation and cursor mode.
    :rtype: str or None
    """
    binding_function_names = (
        RETAINED_PAGE_BINDING_FUNCTION_NAMES
        if uses_cursor
        else STATELESS_PAGE_BINDING_FUNCTION_NAMES
    )
    return binding_function_names.get(op)
