# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Patch results and destinations when regions are excluded on the client, the request, or both."""

import asyncio
import time
import uuid
from contextlib import AsyncExitStack, ExitStack
from unittest.mock import patch

import pytest

from _fault_evidence import driver_handle
from azure.cosmos import _rust, exceptions
from config import clients, resources, settings
from create_item._routing import (
    CREATE_ITEM_TEST_DATA, DEFAULT_LOCATION, PREFERRED_LOCATIONS, WRITE_LOCATION,
    expected_write_region, normalize_region,
)
from delete_item._routing import requires_account_regions

pytestmark = [pytest.mark.cosmosCircuitBreaker, pytest.mark.cosmosMultiRegion, pytest.mark.cosmosAADCircuitBreaker]


@pytest.fixture(scope="module")
def orders():
    # Use the shared hierarchical (/pk1, /pk2) container created at session start.
    database_id = settings.TestSettings.TEST_DATABASE_ID
    with clients.create_setup_client() as setup:
        yield database_id, setup.get_database_client(database_id).get_container_client(
            settings.TestSettings.TEST_MULTI_PARTITION_PREFIX_PK_CONTAINER_ID
        )


@pytest.fixture(scope="module")
def regional_readers():
    """One key client per account region, each pinned to that region by excluding the others."""
    regions = []
    if not settings.TestSettings.is_emulator:
        writes, reads = resources.account_regions()
        regions = list(dict.fromkeys([*writes, *reads]))
    if len(regions) < 2:
        yield []
        return
    with ExitStack() as stack:
        readers = []
        for region in regions:
            client = stack.enter_context(clients.create_setup_client(
                preferred_locations=[region], excluded_locations=[other for other in regions if other != region]))
            readers.append(client.get_database_client(settings.TestSettings.TEST_DATABASE_ID).get_container_client(
                settings.TestSettings.TEST_MULTI_PARTITION_PREFIX_PK_CONTAINER_ID))
        yield readers


def wait_for_seed(readers, item_id, key, timeout=60):
    """Wait until every region can read the new item.

    The patch may be routed to a region other than the one that created the item; it must not
    see 404 only because replication has not caught up.
    """
    deadline = time.monotonic() + timeout
    for reader in readers:
        while True:
            try:
                reader.read_item(item_id, key)
                break
            except exceptions.CosmosResourceNotFoundError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.5)


@pytest.fixture(scope="module", params=[False, pytest.param(True, marks=requires_account_regions)], ids=["result", "regions"])
def account_regions(request):
    if not request.param:
        return None
    with clients.create_setup_client() as client:
        # The client connects on its first item operation; reading a missing item is enough.
        container = client.get_database_client(settings.TestSettings.TEST_DATABASE_ID).get_container_client(
            settings.TestSettings.TEST_MULTI_PARTITION_PREFIX_PK_CONTAINER_ID)
        with pytest.raises(exceptions.CosmosResourceNotFoundError):
            container.read_item(uuid.uuid4().hex, ["customer", "missing"])
        regions = _rust._debug_cached_account_regions(driver_handle(client))
    writes, reads = regions
    preferred = set(map(normalize_region, PREFERRED_LOCATIONS))
    if not preferred.issubset(map(normalize_region, reads)) or (
        len(writes) > 1 and not preferred.issubset(map(normalize_region, writes))
    ):
        pytest.skip("environment-gap: the account lacks the configured regions for the exclusion matrix.")
    return regions


async def check_patch(orders, row, asynchronous, account_regions, regional_readers):
    database_id, orders = orders
    client_exclusions, request_exclusions, expected = row
    factory = clients.create_data_client_async if asynchronous else clients.create_data_client
    item_id = uuid.uuid4().hex
    key = ["customer", item_id]
    orders.create_item({"id": item_id, "pk1": key[0], "pk2": key[1]})
    wait_for_seed(regional_readers, item_id, key)
    async with AsyncExitStack() as stack:
        client = factory(preferred_locations=PREFERRED_LOCATIONS, excluded_locations=client_exclusions)
        if asynchronous:
            await stack.enter_async_context(client)
        else:
            stack.enter_context(client)
        container = client.get_database_client(database_id).get_container_client(orders.id)
        kwargs = {} if request_exclusions is None else {"excluded_locations": request_exclusions}
        name = "patch_item_async" if asynchronous else "patch_item"
        send_patch = getattr(_rust, name)
        attempts = []

        def capture(handle, prepared, **options):
            assert prepared.settings.excluded_locations == (None if request_exclusions is None else tuple(request_exclusions))
            result = send_patch(handle, prepared, **{**options, "include_attempts": True})

            def record(pair):
                response, diagnostics = pair
                attempts.extend(diagnostics["attempts"])
                return pair if options.get("include_attempts") else response

            async def finish():
                return record(await result)

            return finish() if asynchronous else record(result)

        with patch.object(_rust, name, side_effect=capture) as call:
            result = container.patch_item(item_id, key, [{"op": "add", "path": "/test_data", "value": item_id}], **kwargs)
            if asynchronous:
                result = await result
            call.assert_called_once()
        assert result["test_data"] == item_id
        # The independent setup client may read from a different replica.
        token = result.get_response_headers()["x-ms-session-token"]
        assert orders.read_item(item_id, key, session_token=token)["test_data"] == item_id
        if account_regions is not None:
            expected_read = WRITE_LOCATION if expected == DEFAULT_LOCATION else expected
            assert {normalize_region(a["region"]) for a in attempts} == {
                normalize_region(expected_read), expected_write_region(account_regions, expected)
            }


@pytest.mark.parametrize("row", CREATE_ITEM_TEST_DATA)
def test_patch_item_excluded_locations(orders, row, account_regions, regional_readers):
    asyncio.run(check_patch(orders, row, False, account_regions, regional_readers))


@pytest.mark.asyncio(loop_scope="class")
class TestExcludedLocationsAsync:
    @pytest.mark.parametrize("row", CREATE_ITEM_TEST_DATA)
    async def test_patch_item_excluded_locations_async(self, orders, row, account_regions, regional_readers):
        await check_patch(orders, row, True, account_regions, regional_readers)
