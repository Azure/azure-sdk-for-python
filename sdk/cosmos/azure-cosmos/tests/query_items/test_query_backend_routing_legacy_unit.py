# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Compatibility controls for the retiring Python query path."""

import asyncio
from unittest.mock import MagicMock

import pytest
from azure.core.utils import CaseInsensitiveDict
from azure.cosmos import _base as base_helpers, http_constants
from azure.cosmos._backend.legacy import LEGACY_BACKEND
from azure.cosmos.aio._backend.legacy import ASYNC_LEGACY_BACKEND
from azure.cosmos._availability_strategy_config import CrossRegionHedgingStrategy
from query_items import test_query_backend_routing_unit as routing
from query_items.test_query_backend_routing_unit import database_feed, listing_client as rust_listing_client


@pytest.fixture
def listing_client(rust_listing_client):
    client, conn, _, is_async = rust_listing_client
    conn._backend = ASYNC_LEGACY_BACKEND if is_async else LEGACY_BACKEND
    client._adapter = conn._backend
    client._client_context = routing.CosmosClientContext(conn._backend, response_state=conn._response_state)

    def response(*_args, **_kwargs):
        headers = CaseInsensitiveDict({
            "x-ms-continuation": "next-db-page",
            "x-ms-activity-id": "legacy-page",
        })
        conn.last_response_headers = headers
        return {"Databases": [{"id": "db-1"}]}, headers

    conn._CosmosClientConnection__Get.side_effect = response
    conn._CosmosClientConnection__Post.side_effect = response
    conn._UpdateSessionIfRequired = MagicMock()
    return rust_listing_client


@pytest.mark.parametrize("option", ["session_token", "populate_query_metrics", "availability_strategy"])
@pytest.mark.parametrize("value", [None, False, True, "unused", CrossRegionHedgingStrategy()])
def test_database_feed_rejects_irrelevant_arguments_before_iteration_legacy(listing_client, database_feed, option, value):
    routing._database_feed_rejects_irrelevant_arguments_before_iteration(listing_client, database_feed, option, value)


@pytest.mark.parametrize("value", [None, False, True])
@pytest.mark.parametrize("query", [None, "SELECT * FROM root r"])
@pytest.mark.parametrize("source", ["keyword", "request_options", "feed_options"])
def test_query_databases_rejects_cross_partition_option_before_iteration_legacy(listing_client, value, query, source):
    routing._query_databases_rejects_cross_partition_option_before_iteration(listing_client, value, query, source)


@pytest.mark.asyncio
async def test_database_feed_timeout_resets_per_page_and_replay_legacy(listing_client, database_feed, monkeypatch):
    _, conn, backend, _ = listing_client
    await routing._database_feed_timeout_resets_per_page_and_replay(listing_client, database_feed, monkeypatch)
    backend.execute_pages.assert_not_called()
    assert conn._CosmosClientConnection__Get.call_count + conn._CosmosClientConnection__Post.call_count == 3


@pytest.mark.asyncio
@pytest.mark.parametrize("fetch_first", [False, True])
async def test_database_feed_retains_existing_operation_scope_checks_legacy(listing_client, database_feed, monkeypatch, fetch_first):
    _, conn, backend, _ = listing_client
    await routing._database_feed_retains_existing_operation_scope_checks(listing_client, database_feed, monkeypatch, fetch_first)
    backend.execute_pages.assert_not_called()
    assert conn._CosmosClientConnection__Get.call_count + conn._CosmosClientConnection__Post.call_count == int(fetch_first)


@pytest.mark.asyncio
@pytest.mark.parametrize("is_async", [False, True])
async def test_explicit_legacy_query_preparation(monkeypatch, is_async):
    conn = routing._new_async_connection() if is_async else routing._new_sync_connection()
    conn._backend = ASYNC_LEGACY_BACKEND if is_async else LEGACY_BACKEND
    await routing._check_query_preparation(conn, monkeypatch, is_async, "legacy")


def test_list_databases_core_python_path_sends_initial_headers_legacy(monkeypatch):
    """When the call runs on the old path, ``initial_headers`` still works.

    A customer passing ``initial_headers`` can override one of the client's own
    headers for that one call. This checks the override is applied to the
    request and that the client's stored headers are left alone afterwards, so
    the next call is unaffected.
    """
    conn = routing._new_sync_connection()
    conn._backend = LEGACY_BACKEND
    conn.default_headers = {"x-default-header": "default", "x-override": "default"}
    captured_headers = []

    monkeypatch.setattr(
        base_helpers,
        "GetHeaders",
        lambda _conn, initial_headers, *args, **kwargs: dict(initial_headers),
    )
    monkeypatch.setattr(base_helpers, "set_session_token_header", lambda *args, **kwargs: None)

    def _get(_path, _request_params, headers, **kwargs):
        captured_headers.append(dict(headers))
        return {"Databases": []}, CaseInsensitiveDict()

    monkeypatch.setattr(conn, "_CosmosClientConnection__Get", _get)
    monkeypatch.setattr(conn, "_UpdateSessionIfRequired", lambda *args, **kwargs: None)

    conn._CosmosClientConnection__QueryFeed(
        "/dbs",
        http_constants.ResourceType.Database,
        "",
        lambda result: result["Databases"],
        lambda _, body: body,
        None,
        {
            "initialHeaders": {
                "x-customer-header": "sent",
                "x-override": "customer",
            }
        },
    )

    assert captured_headers == [
        {
            "x-default-header": "default",
            "x-customer-header": "sent",
            "x-override": "customer",
        }
    ]
    assert conn.default_headers == {"x-default-header": "default", "x-override": "default"}


def test_async_list_databases_core_python_path_sends_initial_headers_legacy(monkeypatch):
    """The async legacy database feed honors the same initial_headers contract."""
    async def _run() -> None:
        conn = routing._new_async_connection()
        conn._backend = ASYNC_LEGACY_BACKEND
        conn.default_headers = {"x-default-header": "default", "x-override": "default"}
        captured_headers = []

        async def _set_session_token_header(*args, **kwargs):
            return None

        monkeypatch.setattr(
            base_helpers,
            "GetHeaders",
            lambda _conn, initial_headers, *args, **kwargs: dict(initial_headers),
        )
        monkeypatch.setattr(
            base_helpers,
            "set_session_token_header_async",
            _set_session_token_header,
        )

        async def _capturing_get(_path, _request_params, headers, **kwargs):
            captured_headers.append(dict(headers))
            return {"Databases": []}, CaseInsensitiveDict()

        monkeypatch.setattr(conn, "_CosmosClientConnection__Get", _capturing_get)
        monkeypatch.setattr(conn, "_UpdateSessionIfRequired", lambda *args, **kwargs: None)

        await conn._CosmosClientConnection__QueryFeed(
            "/dbs",
            http_constants.ResourceType.Database,
            "",
            lambda result: result["Databases"],
            lambda _, body: body,
            None,
            {
                "initialHeaders": {
                    "x-customer-header": "sent",
                    "x-override": "customer",
                }
            },
        )

        assert captured_headers == [
            {
                "x-default-header": "default",
                "x-customer-header": "sent",
                "x-override": "customer",
            }
        ]
        assert conn.default_headers == {"x-default-header": "default", "x-override": "default"}

    asyncio.run(_run())
