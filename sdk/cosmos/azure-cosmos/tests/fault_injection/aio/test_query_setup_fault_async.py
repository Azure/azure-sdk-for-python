# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""A failure while an asynchronous query loads container details leaves the same page iterator usable."""

import asyncio
import os
import time
import uuid

import pytest

from azure.core.exceptions import AzureError
from azure.cosmos.aio import CosmosClient
from config.clients import create_test_client
from config.diagnostics import _extension_operation_count, fault_rule_hit_count_async
from fault_injection._delayed_create import assert_route, emit
from _fault_evidence import set_rule_enabled
from fault_injection._query_resume import (
    PAGE_BUDGET,
    QUERY,
    assert_complete,
    capture_query_calls,
)
from fault_injection._query_setup import (
    assert_guard_failure,
    assert_setup_failure,
    setup_rules,
)

pytestmark = [pytest.mark.cosmosEmulator, pytest.mark.cosmosSdkFaultInjection]


@pytest.mark.asyncio
@pytest.mark.timeout(90)
@pytest.mark.parametrize(
    "inject", [True, False], ids=["cold-metadata-failure", "no-injection"]
)
async def test_query_setup_error_retries_same_iterator_async(
    owned_target, monkeypatch, inject
):
    database_id, observer = owned_target
    partition = uuid.uuid4().hex
    items = [
        {
            "id": f"{partition}-{i}",
            "pk": partition,
            "name": f"order-{i}",
            "state": "confirmed",
        }
        for i in range(3)
    ]
    for item in items:
        await asyncio.to_thread(observer.create_item, item)
    metadata_id, guard_id = "setup-" + uuid.uuid4().hex, "guard-" + uuid.uuid4().hex
    async with create_test_client(
        CosmosClient,
        os.environ["ACCOUNT_HOST"],
        os.environ["ACCOUNT_KEY"],
        read_consistency_strategy="Session",
        retry_throttle_total=0,
        fault_rules=setup_rules(metadata_id, guard_id, observer.id, inject),
    ) as client:
        # Connect with a database read only; do not load this container's details yet.
        database = client.get_database_client(database_id)
        await database.read(timeout=30)
        container = database.get_container_client(observer.id)
        assert (
            await fault_rule_hit_count_async(client, metadata_id)
            == 0
        )
        assert (
            await fault_rule_hit_count_async(client, guard_id) == 0
        )
        calls = capture_query_calls(monkeypatch, asynchronous=True)
        pager = container.query_items(
            QUERY,
            partition_key=partition,
            max_item_count=1,
            timeout=PAGE_BUDGET,
        )
        pages = pager.by_page()
        assert not calls and pages.state.cursor is None
        before = _extension_operation_count()
        error, first = None, None
        start = time.perf_counter()
        try:
            try:
                first = [row async for row in await pages.__anext__()]
            except (AzureError, TimeoutError) as caught:
                error = caught
        finally:
            set_rule_enabled(client, metadata_id, False)
            set_rule_enabled(client, guard_id, False)
        elapsed = time.perf_counter() - start
        after = _extension_operation_count()
        metadata_hits = await fault_rule_hit_count_async(client, metadata_id)
        guard_hits = await fault_rule_hit_count_async(client, guard_id)
        emit(
            "query_setup",
            surface="async",
            database_id=database_id,
            inject=inject,
            error_type=None if error is None else type(error).__name__,
            status=None if error is None else getattr(error, "status_code", None),
            sub_status=None if error is None else getattr(error, "sub_status", None),
            metadata_hits=metadata_hits,
            guard_hits=guard_hits,
            iterator_failed=pages.state.failed,
            can_retry_setup=(
                None
                if pages.state.cursor is None
                else pages.state.cursor.can_retry_setup
            ),
            continuation_present=pages.continuation_token is not None,
            elapsed=elapsed,
            operation_delta=after - before,
        )
        assert_route(before, after)
        assert len(calls) == 1
        cursor = calls[0][1]
        if inject:
            assert first is None
            assert_setup_failure(
                error, pages, cursor, pager.get_response_headers(), metadata_hits, guard_hits, elapsed
            )
            first = [row async for row in await pages.__anext__()]
            recovered = _extension_operation_count()
            assert_route(after, recovered)
            assert len(calls) == 2 and calls[-1][1] is cursor
        else:
            assert error is None and metadata_hits == guard_hits == 0
        assert len(first) == 1 and first[0]["id"] == items[0]["id"]
        assert pager.get_response_headers()["x-ms-activity-id"] and pages.state.cursor is cursor
        assert not pages.state.failed and not cursor.can_retry_setup
        remainder = [row async for page in pages async for row in page]
        assert_complete(first, remainder, items)
        assert pages.state.cursor is None
        assert all(call[1] is cursor for call in calls)
        completed = _extension_operation_count()
        assert completed - before == len(calls)
        assert (
            await fault_rule_hit_count_async(client, metadata_id)
            == metadata_hits
        )
        assert (
            await fault_rule_hit_count_async(client, guard_id) == 0
        )
        emit(
            "query_setup_recovered",
            surface="async",
            database_id=database_id,
            inject=inject,
            same_cursor=True,
            returned_ids=[row["id"] for row in first + remainder],
            expected_ids=[item["id"] for item in items],
            operation_delta=completed - before,
            page_calls=len(calls),
        )
        # A warmed, separate iterator proves the guard really matches QueryItem.
        set_rule_enabled(client, guard_id, True)
        guard_error = None
        guard_pages = container.query_items(
            QUERY,
            partition_key=partition,
            max_item_count=1,
            timeout=PAGE_BUDGET,
        ).by_page()
        try:
            try:
                [row async for row in await guard_pages.__anext__()]
            except (AzureError, TimeoutError) as caught:
                guard_error = caught
        finally:
            set_rule_enabled(client, guard_id, False)
        guard_hits = await fault_rule_hit_count_async(client, guard_id)
        assert_guard_failure(guard_error, guard_hits)
        guard_after = _extension_operation_count()
        assert_route(completed, guard_after)
        assert (
            await fault_rule_hit_count_async(client, metadata_id)
            == metadata_hits
        )
        assert guard_pages.state.failed and guard_pages.state.cursor is None
        emit(
            "query_setup_guard",
            surface="async",
            database_id=database_id,
            hits=guard_hits,
            status=guard_error.status_code,
            sub_status=guard_error.sub_status,
            operation_delta=guard_after - completed,
        )
        for item in items:
            stored = await asyncio.to_thread(
                observer.read_item, item["id"], partition_key=partition
            )
            assert {field: stored[field] for field in item} == item
        emit(
            "query_setup_stored_state",
            surface="async",
            database_id=database_id,
            fields=items,
        )
