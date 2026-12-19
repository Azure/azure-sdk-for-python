# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Check replacement results and serving regions with client and request exclusions."""

import time

import pytest
import pytest_asyncio

from config import clients, settings
from create_item._routing import THIRD_LOCATION
from azure.cosmos import _rust
from _fault_evidence import driver_handle
from _item_routing import assert_regions, expected_write_region, record_item_regions

CONFIG = settings.TestSettings()
DATABASE_ID = CONFIG.TEST_DATABASE_ID
CONTAINER_ID = CONFIG.TEST_MULTI_PARTITION_PREFIX_PK_CONTAINER_ID
PARTITION_KEY = CONFIG.TEST_CONTAINER_PREFIX_PARTITION_KEY
ITEM_ID = 'doc1'
PARTITION_KEY_VALUES = [f'value{i+1}' for i in range(len(PARTITION_KEY))]
PARTITION_KEY_ITEMS = dict(zip(PARTITION_KEY, PARTITION_KEY_VALUES))
TEST_ITEM = {'id': ITEM_ID}
TEST_ITEM.update(PARTITION_KEY_ITEMS)

L0 = "Default"
L1 = settings.TestSettings.WRITE_LOCATION
L2 = settings.TestSettings.READ_LOCATION


@pytest.fixture(scope="class", autouse=True)
def _require_configured_regions():
    # Account inspection is excluded from the client API; use configured test regions.
    if not L1 or not L2:
        pytest.skip("test setup for excluded-locations tests need WRITE_LOCATION and READ_LOCATION set to account "
                    "regions.")
L3 = THIRD_LOCATION

CLIENT_ONLY_TEST_DATA = [
    # preferred_locations, client_excluded_locations, excluded_locations_request
    [[L1, L2], [], None],
    [[L1, L2], [L1], None],
    [[L1, L2], [L1, L2], None],
    [[L1, L2], [L3], None],
]

CLIENT_AND_REQUEST_TEST_DATA = [
    # preferred_locations, client_excluded_locations, excluded_locations_request
    [[L1, L2], [], [L1]],
    [[L1, L2], [L1], [L1]],
    [[L1, L2], [L1, L2], [L1]],
    [[L1, L2], [L1], [L1, L2]],
    [[L1, L2], [L1, L2], [L1, L2]],
    [[L1, L2], [L1], [L2]],
    [[L1, L2], [L1, L2], [L3]],
    [[L1, L2], [L1, L2], []],
]


def get_test_data_with_expected_output(_client_only_output_data, _client_and_request_output_data):
    # Uses every client-only and client-and-request case.
    all_input_test_data = CLIENT_ONLY_TEST_DATA + CLIENT_AND_REQUEST_TEST_DATA
    all_output_data = _client_only_output_data + _client_and_request_output_data
    return [input_data + [output_data] for input_data, output_data in
            zip(all_input_test_data, all_output_data)]


def read_item_test_data():
    client_only_output_data = [[L1], [L2], [L1], [L1]]
    client_and_request_output_data = [[L2], [L2], [L2], [L1], [L1], [L1], [L1], [L1]]
    return get_test_data_with_expected_output(client_only_output_data, client_and_request_output_data)


def write_item_test_data():
    client_only_output_data = [[L1], [L2], [L0], [L1]]
    client_and_request_output_data = [[L2], [L2], [L2], [L0], [L0], [L1], [L1], [L1]]
    return get_test_data_with_expected_output(client_only_output_data, client_and_request_output_data)


def read_and_write_item_test_data():
    read_item = read_item_test_data()
    write_item = write_item_test_data()

    # Combine the expected_locations of read and write item
    for i in range(len(read_item)):
        read_item[i][-1] += write_item[i][-1]
    return read_item


async def init_container_async(client):
    db = client.get_database_client(DATABASE_ID)
    container = db.get_container_client(CONTAINER_ID)
    return db, container


@pytest_asyncio.fixture(scope="class", loop_scope="class", autouse=True)
async def setup_and_teardown_async():
    async with clients.create_data_client_async() as test_client:
        container = test_client.get_database_client(DATABASE_ID).get_container_client(CONTAINER_ID)
        await container.upsert_item(body=TEST_ITEM)
    # Waiting some time for the new items to be replicated to other regions
    time.sleep(3)
    yield


@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosMultiRegion
@pytest.mark.cosmosAADCircuitBreaker
@pytest.mark.asyncio(loop_scope="class")
@pytest.mark.usefixtures("setup_and_teardown_async")
class TestExcludedLocationsAsync:
    @pytest.mark.parametrize('test_data', read_and_write_item_test_data())
    async def test_replace_item_result_with_excluded_locations(self, test_data):
        result = await self._replace_item(test_data)
        assert result["id"] == ITEM_ID

    async def _replace_item(self, test_data):
        # Init test variables
        preferred_locations, client_excluded_locations, request_excluded_locations, expected = test_data

        # Client setup
        async with clients.create_data_client_async(
                preferred_locations=preferred_locations,
                excluded_locations=client_excluded_locations) as client:
            db, container = await init_container_async(client)

            options = {} if request_excluded_locations is None else {"excluded_locations": request_excluded_locations}
            with record_item_regions("replace_item_async") as attempts:
                result = await container.replace_item(ITEM_ID, body=TEST_ITEM, no_response=False, **options)
            region = expected_write_region(_rust._debug_cached_account_regions(driver_handle(client)), expected[-1])
            assert_regions(attempts, [region])
            return result
