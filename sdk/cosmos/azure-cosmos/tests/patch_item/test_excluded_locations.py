# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Patch results and destinations for the original read/write exclusion matrix."""

import asyncio
import uuid
from contextlib import AsyncExitStack
from unittest.mock import patch

import pytest

from azure.cosmos import PartitionKey, _rust
from common.throughput_fixtures import owned_database
from config import clients, settings
from create_item._routing import (
    CREATE_ITEM_TEST_DATA, DEFAULT_LOCATION, PREFERRED_LOCATIONS, WRITE_LOCATION,
    expected_write_region, normalize_region,
)
from delete_item._routing import requires_account_regions

pytestmark = [pytest.mark.cosmosCircuitBreaker, pytest.mark.cosmosMultiRegion, pytest.mark.cosmosAADCircuitBreaker]


@pytest.fixture(scope="module")
def orders():
    with clients.create_setup_client(_backend="rust") as setup, owned_database(setup, settings.unique_database_id("patch-regions")) as db:
        yield db.id, db.create_container("orders", PartitionKey(path=["/customer", "/store"], kind="MultiHash"))


@pytest.fixture(scope="module", params=[False, pytest.param(True, marks=requires_account_regions)], ids=["result", "regions"])
def account_regions(request):
    if not request.param:
        return None
    with clients.create_setup_client(_backend="rust") as client:
        regions = _rust._debug_cached_account_regions(client._adapter._ensure_driver_handle())
    writes, reads = regions
    preferred = set(map(normalize_region, PREFERRED_LOCATIONS))
    if not preferred.issubset(map(normalize_region, reads)) or (
        len(writes) > 1 and not preferred.issubset(map(normalize_region, writes))
    ):
        pytest.skip("environment-gap: Patch ENV-1 - the account lacks the configured regions for the exclusion matrix.")
    return regions


async def check_patch(orders, row, asynchronous, account_regions):
    database_id, orders = orders
    client_exclusions, request_exclusions, expected = row
    factory = clients.create_data_client_async if asynchronous else clients.create_data_client
    item_id = uuid.uuid4().hex
    key = ["customer", item_id]
    orders.create_item({"id": item_id, "customer": key[0], "store": key[1]})
    async with AsyncExitStack() as stack:
        client = factory(_backend="rust", preferred_locations=PREFERRED_LOCATIONS, excluded_locations=client_exclusions)
        if asynchronous:
            await stack.enter_async_context(client)
        else:
            stack.enter_context(client)
        container = client.get_database_client(database_id).get_container_client(orders.id)
        kwargs = {} if request_exclusions is None else {"excluded_locations": request_exclusions}
        name = "patch_item_async" if asynchronous else "patch_item"
        native = getattr(_rust, name)
        attempts = []

        def capture(handle, prepared, **options):
            assert prepared.settings.excluded_locations == (None if request_exclusions is None else tuple(request_exclusions))
            result = native(handle, prepared, **{**options, "include_attempts": True})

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
        assert result["test_data"] == orders.read_item(item_id, key)["test_data"] == item_id
        if account_regions is not None:
            expected_read = WRITE_LOCATION if expected == DEFAULT_LOCATION else expected
            assert {normalize_region(a["region"]) for a in attempts} == {
                normalize_region(expected_read), expected_write_region(account_regions, expected)
            }


@pytest.mark.parametrize("row", CREATE_ITEM_TEST_DATA)
def test_patch_item_excluded_locations_rust(orders, row, account_regions):
    # Source: tests/test_excluded_locations.py::TestExcludedLocations.test_patch_item
    asyncio.run(check_patch(orders, row, False, account_regions))


@pytest.mark.asyncio(loop_scope="class")
class TestExcludedLocationsAsync:
    @pytest.mark.parametrize("row", CREATE_ITEM_TEST_DATA)
    async def test_patch_item_excluded_locations_async_rust(self, orders, row, account_regions):
        # Source: tests/test_excluded_locations_async.py::TestExcludedLocationsAsync.test_patch_item_async
        await check_patch(orders, row, True, account_regions)
