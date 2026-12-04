# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Offline checks that one create makes one call to azure.cosmos._rust.

The compiled part of the SDK (azure.cosmos._rust) and the clock are faked; the
SDK code above them is real. Each test runs with the sync and the async client.
"""

import pytest

from azure.cosmos._backend.binding_adapter import BindingAdapter
from azure.cosmos.aio._backend.binding_adapter import AsyncBindingAdapter
from azure.cosmos.exceptions import CosmosClientTimeoutError
from create_item.test_create_item_contract_unit import (  # pylint: disable=unused-import
    point_create, point_read,
)

# Run every test with the sync and the async client.
pytestmark = pytest.mark.parametrize(
    "point_read", [(False, True), (True, True)], ids=["sync-rust", "async-rust"], indirect=True
)


@pytest.fixture
def rust_create(point_create):
    assert point_create.current_path
    assert isinstance(point_create.connection._adapter, (BindingAdapter, AsyncBindingAdapter))
    point_create.connection.CreateItem.side_effect = AssertionError("Rust create fell back to the old request path")
    point_create.proxy.read.side_effect = AssertionError("Rust create looked up the container on the old request path")
    yield point_create
    point_create.connection.CreateItem.assert_not_called()
    point_create.proxy.read.assert_not_called()


@pytest.mark.parametrize("legacy_cache_populated", [False, True])
def test_create_ignores_saved_container_settings_rust(rust_create, legacy_cache_populated):
    """The create identifies the container only by its link.

    A container id or partition key path saved earlier isn't used, so out-of-date
    saved values can't send the item to the wrong place.
    """
    if legacy_cache_populated:
        rust_create.proxy._client_context.container_metadata.properties["dbs/db/colls/c"] = {
            "_rid": "stale-python-rid", "partitionKey": {"paths": ["/obsolete"], "kind": "Hash"},
        }
    created = rust_create.call({"id": "item", "pk": "A"})
    assert created["id"] == "item"
    assert rust_create.compiled_calls == 1
    prepared = rust_create.prepared
    assert prepared.op == "create_item"
    assert prepared.container_link == "dbs/db/colls/c"
    assert prepared.partition_key.kind == "extract"
    assert prepared.settings.resource.container_rid is None
    assert "x-ms-cosmos-intended-collection-rid" not in prepared.headers


@pytest.mark.parametrize("excluded", [[], ["West US"], ["West US", "East US"]])
def test_excluded_regions_reach_rust_create_rust(rust_create, excluded):
    """Excluded regions given to create_item reach azure.cosmos._rust in a single call."""
    supplied = list(excluded)
    created = rust_create.call({"id": "item", "pk": "A"}, excluded_locations=supplied)
    assert created["id"] == "item"
    assert rust_create.compiled_calls == 1
    assert rust_create.prepared.settings.excluded_locations == tuple(excluded)
    # The SDK must not change the caller's list.
    assert supplied == excluded


@pytest.mark.parametrize("init_delay,metadata_delay,write_delay,expires,events", [
    (0.25, 0.5, 0.125, False, [("metadata", 0.75), ("write", 0.25)]),
    (0.25, 0.75, 0, True, [("metadata", 0.75)]),
    (0.25, 0.5, 0.5, True, [("metadata", 0.75), ("write", 0.25)]),
])
def test_startup_lookup_and_create_share_time_limit_rust(
    rust_create, init_delay, metadata_delay, write_delay, expires, events
):
    """Client start-up, the container lookup and the create share one timeout.

    With ``timeout=1``, start-up takes 0.25 seconds, so the lookup gets
    1 - 0.25 = 0.75 seconds and the create gets what the lookup leaves. Each
    event records a step and the seconds it was given. The call fails when a step
    needs more time than is left.
    """
    rust_create.init_delay = init_delay
    rust_create.metadata_delay = metadata_delay
    rust_create.write_delay = write_delay
    if expires:
        with pytest.raises(CosmosClientTimeoutError):
            rust_create.call({"id": "item", "pk": "A"}, timeout=1)
    else:
        assert rust_create.call({"id": "item", "pk": "A"}, timeout=1)["id"] == "item"
    assert rust_create.compiled_calls == 1
    assert rust_create.events == events
    # The fake clock starts at 100, so 101 means one second has passed.
    assert rust_create.clock.now <= 101
