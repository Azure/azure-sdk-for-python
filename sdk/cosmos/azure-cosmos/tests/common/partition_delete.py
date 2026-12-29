# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Shared helpers for delete_all_items_by_partition_key tests."""

import asyncio
from contextlib import contextmanager
import os
import time

import pytest
from azure.cosmos.exceptions import CosmosHttpResponseError


@pytest.fixture
def check_partition_delete_http11(request, monkeypatch):
    """Check only the delete response, not the setup writes or verification reads."""
    if os.environ.get("COSMOSFORCEHTTP11") != "true":
        return

    from azure.cosmos._backend import item_client

    finish = item_client._finish

    def check_response(raw, connection, deadline, context):
        result = finish(raw, connection, deadline, context)
        if context.operation == "delete_all_items_by_partition_key":
            summary = raw[4][1] or ""
            versions = [field for field in summary.split() if field.startswith("partition_delete_http=")]
            assert versions == ["partition_delete_http=http11"], f"Expected an HTTP/1.1 partition delete, got {versions}"
            request.node.user_properties.append(("partition_delete_http", "http11"))
        return result

    monkeypatch.setattr(item_client, "_finish", check_response)


@contextmanager
def partition_delete_enabled():
    """Skip only when partition-key deletion is optional for this account."""
    try:
        yield
    except CosmosHttpResponseError as error:
        message = f"{error.http_error_message} {error}".lower()
        if error.status_code != 400 or "partition key delete feature is disabled" not in message:
            raise
        if os.environ.get("COSMOS_REQUIRE_PARTITION_DELETE", "").lower() == "true":
            raise
        pytest.skip("environment-gap: partition-key deletion is disabled on this account.")


def assert_remaining_items(read_items, expected):
    """Wait up to 30 seconds until the container holds exactly the expected items."""
    deadline = time.monotonic() + 30
    while True:
        items = list(read_items())
        if items == expected:
            return
        if time.monotonic() >= deadline:
            assert items == expected
        time.sleep(0.25)


async def assert_remaining_items_async(read_items, expected):
    """Async version of ``assert_remaining_items``."""
    deadline = time.monotonic() + 30
    while True:
        items = [item async for item in read_items()]
        if items == expected:
            return
        if time.monotonic() >= deadline:
            assert items == expected
        await asyncio.sleep(0.25)
