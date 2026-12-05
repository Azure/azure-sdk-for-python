# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Shared helpers for delete_all_items_by_partition_key tests."""

import asyncio
from contextlib import contextmanager
import time

import pytest
from azure.cosmos.exceptions import CosmosHttpResponseError


@contextmanager
def partition_delete_enabled():
    """Skip the test when partition-key deletion is turned off for the account."""
    try:
        yield
    except CosmosHttpResponseError as error:
        if error.status_code == 400 and "partition key delete feature is disabled" in str(error).lower():
            pytest.skip("environment-gap: partition-key deletion is disabled on this account.")
        raise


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
