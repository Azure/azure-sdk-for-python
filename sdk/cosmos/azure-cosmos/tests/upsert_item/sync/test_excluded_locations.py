# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Upsert results and routing checks for client and request region exclusions."""

import uuid

import pytest

from azure.cosmos import PartitionKey
from azure.cosmos.exceptions import CosmosResourceNotFoundError
from azure.cosmos import _rust
from common.attempt_regions import assert_serving_regions, record_attempts, expected_write_region
from config import clients, settings

CONFIG = settings.TestSettings()
DATABASE_ID = settings.unique_database_id("upsert-exclusions")
CONTAINER_ID = CONFIG.TEST_MULTI_PARTITION_PREFIX_PK_CONTAINER_ID
PARTITION_KEY = CONFIG.TEST_CONTAINER_PREFIX_PARTITION_KEY
PARTITION_KEY_VALUES = [f'value{i+1}' for i in range(len(PARTITION_KEY))]
PARTITION_KEY_ITEMS = dict(zip(PARTITION_KEY, PARTITION_KEY_VALUES))

L0 = "Default"
L1 = settings.TestSettings.WRITE_LOCATION
L2 = settings.TestSettings.READ_LOCATION


L3 = "East US 2"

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
    # Same as the original with TEST_DATA_TYPE == TestDataType.ALL_TESTS.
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


@pytest.fixture(scope="class")
def orders_database():
    if not L1 or not L2 or L1 == L2:
        pytest.skip("environment-gap: configure two distinct account regions in WRITE_LOCATION and READ_LOCATION.")
    with clients.create_setup_client() as client:
        db = client.create_database(DATABASE_ID)
        try:
            db.create_container(CONTAINER_ID, PartitionKey(path=CONFIG.TEST_CONTAINER_PREFIX_PARTITION_KEY_PATH,
                                                          kind="MultiHash"))
            yield DATABASE_ID
        finally:
            client.delete_database(DATABASE_ID)


@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosMultiRegion
@pytest.mark.cosmosAADCircuitBreaker
class TestExcludedLocations:
    @pytest.mark.parametrize("test_data", read_and_write_item_test_data())
    def test_upsert_item_result_with_excluded_locations_rust(self, orders_database, test_data):
        self._upsert(orders_database, test_data)

    def _upsert(self, database_id, test_data):
        preferred, client_exclusions, request_exclusions, expected = test_data
        options = {} if request_exclusions is None else {"excluded_locations": request_exclusions}
        with clients.create_data_client(
            preferred_locations=preferred, excluded_locations=client_exclusions
        ) as client:
            container = client.get_database_client(database_id).get_container_client(CONTAINER_ID)
            item = {"id": str(uuid.uuid4()), **PARTITION_KEY_ITEMS}
            attempts = record_attempts(container)
            saved = container.upsert_item(item, **options)
            region = expected_write_region(_rust._debug_cached_account_regions(client._adapter._ensure_driver_handle()), expected[-1])
            assert_serving_regions(attempts, [region])
            assert saved["id"] == item["id"]
            stored = container.read_item(item["id"], partition_key=PARTITION_KEY_VALUES)
            assert all(stored[key] == value for key, value in item.items())

    @pytest.mark.parametrize("test_data", write_item_test_data())
    def test_delete_item_result_with_excluded_locations_rust(self, orders_database, test_data):
        self._delete(orders_database, test_data)

    def _delete(self, database_id, test_data):
        preferred, client_exclusions, request_exclusions, expected = test_data
        options = {} if request_exclusions is None else {"excluded_locations": request_exclusions}
        with clients.create_data_client(
            preferred_locations=preferred, excluded_locations=client_exclusions
        ) as client:
            container = client.get_database_client(database_id).get_container_client(CONTAINER_ID)
            item = {"id": str(uuid.uuid4()), **PARTITION_KEY_ITEMS}
            container.create_item(item, **options)
            container.upsert_item(item)
            attempts = record_attempts(container)
            container.delete_item(item["id"], partition_key=PARTITION_KEY_VALUES, **options)
            region = expected_write_region(_rust._debug_cached_account_regions(client._adapter._ensure_driver_handle()), expected[-1])
            assert_serving_regions(attempts, [region])
            with pytest.raises(CosmosResourceNotFoundError):
                container.read_item(item["id"], partition_key=PARTITION_KEY_VALUES)
