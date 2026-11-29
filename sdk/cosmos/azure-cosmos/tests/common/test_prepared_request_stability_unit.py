# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Tests that a prepared request does not change after it is built.

Once a request is prepared, later changes to the caller's own dictionaries and lists
must not affect it, in both the sync and async clients.
"""

import asyncio
import json
from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
from types import MappingProxyType

import pytest

from azure.cosmos._backend.contracts import (
    PreparedClientConfig,
    PreparedFaultInjectionRule,
    PreparedPageRequest,
    PreparedRequest,
)
from azure.cosmos._backend.partition_key_input import BindingPartitionKey
from azure.cosmos._backend.request_settings import RequestSettings
from azure.cosmos._backend.binding_adapter import build_binding_request_from_page as sync_page
from azure.cosmos.aio._backend.binding_adapter import build_binding_request_from_page as async_page


def test_frozen_mapping_is_a_value_mapping_not_a_hash_key_rust():
    """A frozen mapping compares equal to a normal dictionary with the same content,
    but it cannot be hashed.
    """
    from azure.cosmos._backend._immutable import FrozenMapping

    value = FrozenMapping({"order": "order-42"})
    assert value == {"order": "order-42"}
    with pytest.raises(TypeError, match="unhashable"):
        hash(value)


def point(**kwargs):
    """Build a prepared `read_item` request for the tests in this file."""
    return PreparedRequest(
        op="read_item",
        container_link="dbs/bank/colls/accounts",
        body_bytes=kwargs.pop("body_bytes", b""),
        partition_key=BindingPartitionKey("components", ("customer-1",)),
        item_id="account-1",
        **kwargs,
    )


@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize("item_id", [None, "different-name"])
def test_delete_item_self_link_takes_priority_over_item_id_rust(asynchronous, item_id):
    """When `delete_item` is given a `_self` link, the link is used to find the item,
    so the item ID can be missing or different.

    The call gets past the item check and fails only on the fake client handle.
    """
    from azure.cosmos import _rust

    prepared = replace(
        point(),
        op="delete_item",
        item_id=item_id,
        item_self_link="dbs/AQAAAA==/colls/AQAAAIABAAA=/docs/AQAAAIABAAABAAAAAAAAAA==/",
    )
    function = _rust.delete_item_async if asynchronous else _rust.delete_item
    # The item target is accepted; only the fake client handle is rejected.
    with pytest.raises(TypeError, match="_DriverHandle"):
        function("not-a-handle", prepared)


@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize("link", ["", "dbs/db/colls/c", "dbs/db/colls/c/docs/"])
def test_delete_item_rejects_bad_self_link_before_handle_check_rust(asynchronous, link):
    """`delete_item` rejects an empty or incomplete `_self` link with `ValueError`
    before it checks the client handle.
    """
    from azure.cosmos import _rust

    prepared = replace(point(), op="delete_item", item_self_link=link)
    function = _rust.delete_item_async if asynchronous else _rust.delete_item
    with pytest.raises(ValueError, match="target _self"):
        function("not-a-handle", prepared)


@pytest.mark.parametrize("factory", [point, lambda **kw: PreparedPageRequest(
    op="query_items", container_link="dbs/bank/colls/accounts", query="SELECT * FROM c", **kw
)])
@pytest.mark.parametrize("readonly_view", [False, True])
def test_headers_are_owned_and_readonly_rust(factory, readonly_view):
    """A prepared request keeps its own copy of the headers. Later changes to the
    caller's dictionary do not affect it, and the copy cannot be changed.
    """
    original = {"x-customer": "original"}
    prepared = factory(headers=MappingProxyType(original) if readonly_view else original)
    original["x-customer"] = "changed"
    original["x-new"] = "later"
    assert dict(prepared.headers) == {"x-customer": "original"}
    with pytest.raises(TypeError):
        prepared.headers["x-customer"] = "changed"
    assert deepcopy(prepared.headers) == prepared.headers


@pytest.mark.parametrize("adapter", [sync_page, async_page])
def test_nested_query_parameters_keep_json_shape_and_previous_pages_rust(adapter):
    """Query parameters are copied when the request is prepared, including nested
    values.

    Later changes to the caller's list do not affect the request body, the copy
    cannot be changed, and the next page reuses the same parameters and headers with
    only the continuation token changed.
    """
    parameters = [{"name": "@values", "value": {"values": [1, {"flag": True}, None]}}]
    page = PreparedPageRequest(
        op="query_items", container_link="dbs/bank/colls/accounts",
        query="SELECT VALUE @values", parameters=parameters,
        headers={"x-custom": "original"}, continuation="first",
    )
    expected = {"query": "SELECT VALUE @values", "parameters": deepcopy(parameters)}
    parameters[0]["value"]["values"][1]["flag"] = False
    parameters.append({"name": "@other", "value": []})
    with pytest.raises(TypeError):
        page.parameters[0]["value"]["values"][1]["flag"] = False
    with pytest.raises(TypeError):
        page.parameters[0]["value"]["values"][0] = 2
    next_page = replace(page, continuation="second")
    first, second = adapter(page), adapter(next_page)
    assert json.loads(first.body_bytes) == expected
    assert second.body_bytes == first.body_bytes
    assert first.settings.query.continuation == "first"
    assert second.settings.query.continuation == "second"
    assert next_page.parameters is page.parameters
    assert next_page.headers is page.headers


@pytest.mark.parametrize("adapter", [sync_page, async_page])
def test_change_feed_snapshot_and_cursor_ownership_rust(adapter):
    """Change feed settings are copied when the request is prepared and cannot be
    changed. The cursor object is kept as is when the next page is prepared.
    """
    settings = {"mode": "LatestVersion", "feed_range": ["", "FF"]}
    cursor = object()
    page = PreparedPageRequest(
        op="query_items_change_feed", container_link="dbs/bank/colls/accounts",
        change_feed=settings, cursor=cursor,
    )
    settings["feed_range"][1] = "EE"
    with pytest.raises(TypeError):
        page.change_feed["feed_range"][0] = "AA"
    assert json.loads(adapter(page).body_bytes) == {
        "mode": "LatestVersion", "feed_range": ["", "FF"]
    }
    assert replace(page, continuation="next").cursor is cursor


def test_retained_query_reuses_exact_bytes_rust():
    """When a query body is already given as bytes, the same bytes object is sent for
    every page, in both the sync and async clients.
    """
    body = b'{"query":"SELECT @p","parameters":[{"name":"@p","value":[1,2]}]}'
    page = PreparedPageRequest(
        op="query_items", container_link="dbs/bank/colls/accounts",
        query="SELECT @p", parameters=({"name": "@p", "value": [1, 2]},),
        query_body=body,
    )
    assert sync_page(page).body_bytes is body
    assert async_page(replace(page, continuation="next")).body_bytes is body


def test_nested_readonly_view_is_snapshotted_not_trusted_rust():
    """A read-only view inside a query parameter is still copied, because the
    dictionary behind it could change later.
    """
    nested = {"values": [1, 2]}
    page = PreparedPageRequest(
        op="query_items", container_link="", query="SELECT @p",
        parameters=({"name": "@p", "value": MappingProxyType(nested)},),
    )
    nested["values"].append(3)
    assert json.loads(sync_page(page).body_bytes)["parameters"][0]["value"] == {
        "values": [1, 2]
    }


@pytest.mark.parametrize("kind", ["mapping", "list"])
def test_cyclic_query_data_is_rejected_but_shared_children_are_allowed_rust(kind):
    """Query parameters that contain themselves are rejected with `ValueError`. The
    same child value used twice is allowed.
    """
    value = {} if kind == "mapping" else []
    if kind == "mapping":
        value["self"] = value
    else:
        value.append(value)
    with pytest.raises(ValueError, match="Circular reference"):
        PreparedPageRequest(op="query_items", container_link="", parameters=(value,))
    child = {"value": [1]}
    page = PreparedPageRequest(
        op="query_items", container_link="", query="SELECT @p",
        parameters=({"name": "@p", "value": [child, child]},),
    )
    assert json.loads(sync_page(page).body_bytes)["parameters"][0]["value"] == [
        {"value": [1]}, {"value": [1]}
    ]


def test_unsupported_nested_values_are_not_silently_stringified_rust():
    """A query parameter value that cannot be written as JSON is rejected with
    `TypeError` instead of being turned into a string.
    """
    with pytest.raises(TypeError, match="Unsupported prepared JSON"):
        PreparedPageRequest(
            op="query_items", container_link="",
            parameters=({"name": "@p", "value": object()},),
        )


@pytest.mark.parametrize("factory", [point, lambda **kw: PreparedPageRequest(
    op="query_items", container_link="dbs/bank/colls/accounts", **kw
)])
def test_settings_are_typed_and_reused_without_revalidation_rust(factory):
    """Request settings must be a `RequestSettings` object. The same object is kept on
    the request, and it cannot be changed.
    """
    settings = RequestSettings(excluded_locations=("West US",))
    prepared = factory(settings=settings)
    assert prepared.settings is settings
    with pytest.raises(FrozenInstanceError):
        settings.priority = "High"
    with pytest.raises(TypeError, match="RequestSettings"):
        factory(settings={"priority": "High"})


@pytest.mark.parametrize("body", [bytearray(b"{}"), memoryview(b"{}"), {}])
def test_point_body_must_already_be_immutable_bytes_rust(body):
    """The body of a single-item request must be `bytes`. Types that can be changed,
    such as `bytearray`, `memoryview` or a dictionary, are rejected.
    """
    with pytest.raises(TypeError, match="bytes"):
        point(body_bytes=body)


@pytest.mark.parametrize("headers", [{"x": []}, {1: "value"}, []])
def test_headers_reject_mutable_or_nonstring_values_rust(headers):
    """Headers must be a mapping of strings to strings. Anything else is rejected with
    `TypeError`.
    """
    with pytest.raises(TypeError, match="headers"):
        point(headers=headers)


def test_client_config_snapshots_sequences_and_rejects_mutable_rule_fields_rust():
    """Client settings keep their own copies of location and fault injection lists.
    Values that can be changed, such as lists, are rejected inside these fields.
    """
    preferred, excluded = ["West US"], ["East US"]
    rule = PreparedFaultInjectionRule("test", "Read", 429)
    rules = [rule]
    config = PreparedClientConfig(
        preferred_locations=preferred, excluded_locations=excluded,
        fault_injection_rules=rules,
    )
    preferred.append("North Europe")
    excluded.clear()
    rules.clear()
    assert config.preferred_locations == ("West US",)
    assert config.excluded_locations == ("East US",)
    assert config.fault_injection_rules == (rule,)
    with pytest.raises(TypeError):
        PreparedFaultInjectionRule([], "Read", 429)
    with pytest.raises(TypeError):
        PreparedClientConfig(preferred_locations=[[]])


def test_changing_source_while_async_call_waits_does_not_change_request_rust():
    """Changing the caller's headers while an async call is waiting does not change the
    headers of the prepared request.
    """
    async def run():
        headers = {"x-customer": "original"}
        prepared = point(headers=headers)
        ready, release = asyncio.Event(), asyncio.Event()

        async def fake_call():
            ready.set()
            await release.wait()
            return dict(prepared.headers)

        task = asyncio.create_task(fake_call())
        await ready.wait()
        headers["x-customer"] = "changed"
        release.set()
        assert await task == {"x-customer": "original"}

    asyncio.run(run())


def test_installed_read_item_accepts_header_copy_before_handle_check_rust():
    """The installed `read_item` function accepts the copied headers of a prepared
    request. The call then fails only because no client handle is given.
    """
    from azure.cosmos import _rust

    with pytest.raises(TypeError, match="_DriverHandle"):
        _rust.read_item(None, point(headers={"x-test": "True"}))


@pytest.mark.parametrize("async_mode", [False, True])
def test_installed_page_reader_copies_body_without_iterating_it_rust(async_mode):
    """The installed page function copies a query body directly, without going through
    it one byte at a time in Python.
    """
    from azure.cosmos import _rust

    class Body(bytes):
        def __iter__(self):
            raise AssertionError("body must be copied directly")

    cursor = _rust._ItemFeedCursor()
    page = PreparedPageRequest(
        op="query_items", container_link="dbs/bank/colls/accounts",
        query_body=Body(b'{"query":"SELECT * FROM c"}'), cursor=cursor,
    )
    fetch_page = (
        _rust.fetch_page_with_cursor_async if async_mode
        else _rust.fetch_page_with_cursor
    )
    with pytest.raises(TypeError, match="_DriverHandle"):
        fetch_page(None, sync_page(page), cursor)
