# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Live create failures and recovery.

Most tests make a create fail with an injected fault, read the item back to check
that nothing was stored, then turn the fault off and check that the same create
works. One test injects no fault: it checks that the ``indexing_directive`` setting
has the same effect on query results as on the old request path.

A ``ResponseTimeout`` fault fails the request before it is sent. It shows nothing
about a write the service stored but whose reply was lost.
"""

import asyncio
from contextlib import AsyncExitStack
import inspect
import os
import uuid

import pytest
import pytest_asyncio

from azure.core.exceptions import ServiceResponseError
from azure.cosmos import CosmosClient, PartitionKey, exceptions
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from config.diagnostics import fault_rule_hit_count, fault_rule_hit_count_async
from create_item._input_variants import assert_fields, observe_rust_create
from create_item._input_variants import (  # pylint: disable=unused-import
    _make_variant_container_fixture,
    _variant_database_fixture,
)
from fault_injection._query_resume import set_rule

pytestmark = [
    pytest.mark.cosmosSdkFaultInjection,
    pytest.mark.cosmosEmulator,
    pytest.mark.asyncio,
]


async def invoke(method, *args, **kwargs):
    if inspect.iscoroutinefunction(method):
        return await method(*args, **kwargs)
    return await asyncio.to_thread(method, *args, **kwargs)


@pytest.fixture(params=[False, True], ids=["sync", "async"])
def asynchronous(request):
    return request.param


@pytest.fixture
def observer(make_variant_container):
    return make_variant_container(PartitionKey(path="/pk"))


@pytest_asyncio.fixture
async def fault_client(asynchronous):
    async with AsyncExitStack() as stack:

        async def make(rules):
            client_type = AsyncCosmosClient if asynchronous else CosmosClient
            client = client_type(
                os.environ["ACCOUNT_HOST"],
                os.environ["ACCOUNT_KEY"],
                _backend="rust",
                consistency_level="Session",
                timeout=20,
                retry_throttle_total=0,
                _fault_injection_rules=rules,
            )
            if asynchronous:
                await stack.enter_async_context(client)
            else:
                stack.enter_context(client)
            await invoke(client._adapter._ensure_driver_handle)
            return client

        yield make


def rule(container_id, operation_type="CreateItem", **result):
    return {
        "id": uuid.uuid4().hex,
        "operation_type": operation_type,
        "container_id": container_id,
        "probability": 1.0,
        **result,
    }


def target(client, database, observer):
    return client.get_database_client(database.id).get_container_client(observer.id)


async def assert_absent(observer, body):
    with pytest.raises(exceptions.CosmosResourceNotFoundError) as caught:
        await invoke(observer.read_item, body["id"], partition_key=body["pk"])
    assert caught.value.status_code == 404


async def assert_recovery(client, container, observer, body, fault, rust_create):
    handle = await invoke(client._adapter._ensure_driver_handle)
    set_rule(handle, fault["id"], False)
    rust_create.reset_mock()
    created = await invoke(container.create_item, body)
    rust_create.assert_called_once()
    assert_fields(created, body)
    assert_fields(await invoke(observer.read_item, body["id"], partition_key=body["pk"]), body)
    with pytest.raises(exceptions.CosmosResourceExistsError) as duplicate:
        await invoke(container.create_item, body)
    assert duplicate.value.status_code == 409
    assert_fields(await invoke(observer.read_item, body["id"], partition_key=body["pk"]), body)


@pytest.mark.parametrize("error_type", ["ConnectionError", "ResponseTimeout"])
async def test_unsent_transport_failure_and_recovery_rust(
    asynchronous, fault_client, variant_database, observer, monkeypatch, error_type
):
    fault = rule(observer.id, error_type=error_type)
    client = await fault_client([fault])
    container = target(client, variant_database, observer)
    await invoke(container.read)
    rust_create = observe_rust_create(monkeypatch, client, "rust", asynchronous=asynchronous)
    body = {"id": uuid.uuid4().hex, "pk": "failure", "value": "original"}
    # The error does not say whether the request was sent, so the test reads the
    # item back to check that nothing was stored.
    with pytest.raises(ServiceResponseError) as caught:
        await invoke(container.create_item, body)
    assert caught.value.__cause__ is not None
    assert caught.value.__cause__.__class__.__name__ == "_DriverTransportError"
    rust_create.assert_called_once()
    counter = fault_rule_hit_count_async if asynchronous else fault_rule_hit_count
    assert await invoke(counter, client._adapter, fault["id"]) > 0
    await assert_absent(observer, body)
    await assert_recovery(client, container, observer, body, fault, rust_create)


async def test_operation_deadline_before_service_and_recovery_rust(
    asynchronous, fault_client, variant_database, observer, monkeypatch
):
    fault = rule(observer.id, status_code=502, delay_ms=2000)
    client = await fault_client([fault])
    container = target(client, variant_database, observer)
    await invoke(container.read)
    rust_create = observe_rust_create(monkeypatch, client, "rust", asynchronous=asynchronous)
    body = {"id": uuid.uuid4().hex, "pk": "timeout"}
    with pytest.raises(exceptions.CosmosClientTimeoutError):
        await invoke(container.create_item, body, timeout=1)
    rust_create.assert_called_once()
    counter = fault_rule_hit_count_async if asynchronous else fault_rule_hit_count
    assert await invoke(counter, client._adapter, fault["id"]) == 1
    await assert_absent(observer, body)
    await assert_recovery(client, container, observer, body, fault, rust_create)


@pytest.mark.parametrize("asynchronous", [True], ids=["async"])
async def test_cancel_pending_create_and_recovery_rust(
    asynchronous, fault_client, variant_database, observer, monkeypatch
):
    fault = rule(observer.id, status_code=502, delay_ms=2000)
    client = await fault_client([fault])
    container = target(client, variant_database, observer)
    await container.read()
    rust_create = observe_rust_create(monkeypatch, client, "rust", asynchronous=asynchronous)
    body = {"id": uuid.uuid4().hex, "pk": "cancel"}
    pending = asyncio.create_task(container.create_item(body))
    try:

        async def wait_for_fault_hit():
            while not await fault_rule_hit_count_async(client._adapter, fault["id"]):
                await asyncio.sleep(0.01)

        await asyncio.wait_for(wait_for_fault_hit(), timeout=5)
        assert not pending.done(), "Create completed before cancellation could be exercised"
    finally:
        pending.cancel()
        with pytest.raises(asyncio.CancelledError):
            await pending
    rust_create.assert_called_once()
    await assert_absent(observer, body)
    await assert_recovery(client, container, observer, body, fault, rust_create)


async def test_failed_container_lookup_blocks_create_and_recovers_rust(
    asynchronous, fault_client, variant_database, observer, monkeypatch
):
    """If the first container lookup fails, the create is not sent.

    After the lookup fault is turned off, the create is sent and hits its own
    fault. After that fault is turned off too, the create succeeds.
    """
    lookup_fault = rule(observer.id, "MetadataReadContainer", status_code=403, sub_status=32002)
    create_fault = rule(observer.id, status_code=400, sub_status=32003)
    client = await fault_client([lookup_fault, create_fault])
    container = target(client, variant_database, observer)
    rust_create = observe_rust_create(monkeypatch, client, "rust", asynchronous=asynchronous)
    body = {"id": uuid.uuid4().hex, "pk": "lookup-failure"}
    with pytest.raises(exceptions.CosmosHttpResponseError) as caught:
        await invoke(container.create_item, body)
    assert (caught.value.status_code, caught.value.sub_status) == (403, 32002)
    rust_create.assert_called_once()
    counter = fault_rule_hit_count_async if asynchronous else fault_rule_hit_count
    assert await invoke(counter, client._adapter, lookup_fault["id"]) == 1
    assert await invoke(counter, client._adapter, create_fault["id"]) == 0
    await assert_absent(observer, body)

    handle = await invoke(client._adapter._ensure_driver_handle)
    set_rule(handle, lookup_fault["id"], False)
    with pytest.raises(exceptions.CosmosHttpResponseError) as guarded:
        await invoke(container.create_item, body)
    assert (guarded.value.status_code, guarded.value.sub_status) == (400, 32003)
    assert await invoke(counter, client._adapter, create_fault["id"]) == 1
    await assert_absent(observer, body)
    await assert_recovery(client, container, observer, body, create_fault, rust_create)


async def test_create_indexing_directive_matches_legacy_rust(
    asynchronous, fault_client, variant_database, observer, monkeypatch
):
    async def create_items(container, marker):
        diagnostics = {}
        for mode, options in (
            ("default", {}),
            ("include", {"indexing_directive": "Include"}),
            ("exclude", {"indexing_directive": "Exclude"}),
        ):
            body = {"id": mode, "pk": marker, "marker": marker}
            created = await invoke(container.create_item, body, **options)
            # Save the create's transport evidence before the observer performs a read.
            diagnostics[mode] = created.get_response_headers().get(
                "x-ms-cosmos-sdk-diagnostics", "<missing create diagnostics; transport unconfirmed>"
            )
            assert_fields(created, body)
            assert_fields(await invoke(observer.read_item, mode, partition_key=marker), body)
        return diagnostics

    client = await fault_client([])
    container = target(client, variant_database, observer)
    rust_create = observe_rust_create(monkeypatch, client, "rust", asynchronous=asynchronous)
    marker = uuid.uuid4().hex
    create_diagnostics = await create_items(container, marker)
    assert rust_create.call_count == 3
    assert [call.args[1].settings.item.indexing_directive for call in rust_create.call_args_list] == [
        None,
        "Include",
        "Exclude",
    ]

    def indexed_ids(marker):
        return {
            row["id"]
            for row in observer.query_items(
                "SELECT c.id FROM c WHERE c.marker = @marker ORDER BY c.id",
                parameters=[{"name": "@marker", "value": marker}],
                partition_key=marker,
            )
        }

    # data_plane/gateway_v2 identifies Gateway 2.0; metadata/gateway does not.
    transport_evidence = "Create diagnostics (use data_plane entries, not metadata):\n" + "\n".join(
        f"{mode}: {create_diagnostics[mode]}" for mode in ("exclude", "include", "default")
    )
    print(transport_evidence)
    # The local emulator can return Exclude items for legacy writes too.
    # Compare separate partitions in the same container rather than assuming exclusion.
    legacy_marker = uuid.uuid4().hex
    with CosmosClient(
        os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"], _backend="core-python", timeout=20
    ) as legacy_client:
        await create_items(target(legacy_client, variant_database, observer), legacy_marker)
    expected = await asyncio.to_thread(indexed_ids, legacy_marker)
    actual = await asyncio.to_thread(indexed_ids, marker)
    print(f"Indexing-directive query results: legacy={sorted(expected)}, rust={sorted(actual)}")
    assert {"default", "include"} <= expected, f"Legacy control items are missing from the query: {expected}"
    assert actual == expected, (
        f"Rust indexing-directive query results differ from legacy: legacy={sorted(expected)}, rust={sorted(actual)}\n"
        f"{transport_evidence}"
    )
