# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Delete exclusion matrix, observing the real delete call.

Uses the shared test database and prefix-key container, like the create tests.
Run on single- and multi-write accounts. The SDK doesn't accept
``multiple_write_locations``, so the expected write region comes from the
account's own regions.
"""

import uuid

import pytest
from _fault_evidence import driver_handle
from config import clients, settings
from delete_item._routing import DELETE_ITEM_TEST_DATA, DeleteRoutingCapture, requires_account_regions

from azure.cosmos import _rust
from azure.cosmos.exceptions import CosmosResourceNotFoundError

CONFIG = settings.TestSettings()
DATABASE_ID = CONFIG.TEST_DATABASE_ID
CONTAINER_ID = CONFIG.TEST_MULTI_PARTITION_PREFIX_PK_CONTAINER_ID
PARTITION_KEY = CONFIG.TEST_CONTAINER_PREFIX_PARTITION_KEY
PARTITION_KEY_VALUES = [f"value{i + 1}" for i in range(len(PARTITION_KEY))]
PARTITION_KEY_ITEMS = dict(zip(PARTITION_KEY, PARTITION_KEY_VALUES))


def create_item_with_excluded_locations(container, body, excluded_locations):
    if excluded_locations is None:
        container.create_item(body=body)
    else:
        container.create_item(body=body, excluded_locations=excluded_locations)


@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosMultiRegion
@pytest.mark.cosmosAADCircuitBreaker
class TestExcludedLocations:
    @requires_account_regions
    @pytest.mark.parametrize("test_data", DELETE_ITEM_TEST_DATA)
    def test_delete_item(self, test_data, monkeypatch):
        self._delete(test_data, monkeypatch, check_region=True)

    @pytest.mark.parametrize("test_data", DELETE_ITEM_TEST_DATA)
    def test_delete_item_result_with_excluded_locations(self, test_data, monkeypatch):
        # Check the delete result independently of the serving region.
        self._delete(test_data, monkeypatch, check_region=False)

    def _delete(self, test_data, monkeypatch, *, check_region):
        preferred_locations, client_excluded_locations, request_excluded_locations, expected_locations = test_data

        # The SDK doesn't accept multiple_write_locations, so this runs once and the
        # account's own write regions decide the expected region.
        capture = DeleteRoutingCapture(monkeypatch)
        with clients.create_data_client(
            preferred_locations=preferred_locations,
            excluded_locations=client_excluded_locations,
        ) as client:
            container = client.get_database_client(DATABASE_ID).get_container_client(CONTAINER_ID)

            # create before delete
            item_id = f"doc2-{str(uuid.uuid4())}"
            body = {"id": item_id}
            body.update(PARTITION_KEY_ITEMS)
            create_item_with_excluded_locations(container, body, request_excluded_locations)

            # API call: delete_item
            container.upsert_item(body)
            if request_excluded_locations is None:
                container.delete_item(item_id, PARTITION_KEY_VALUES)
            else:
                container.delete_item(item_id, PARTITION_KEY_VALUES, excluded_locations=request_excluded_locations)

            # Verify endpoint locations from the region of each delete attempt.
            capture.assert_delete(container.container_link, item_id, request_excluded_locations)
            if check_region:
                regions = _rust._debug_cached_account_regions(driver_handle(client))
                capture.assert_destination(regions, expected_locations[-1])
            with pytest.raises(CosmosResourceNotFoundError):
                container.read_item(item_id, PARTITION_KEY_VALUES)
