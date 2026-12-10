# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Twelve read-exclusion cases, checked against the region of each read attempt."""
from urllib.parse import urlsplit

import pytest

from _fault_evidence import data_plane_attempts, driver_handle

from azure.cosmos import _rust
from config import clients
from config.resources import wait_for_container_aad
from config.settings import TestSettings
from create_item._routing import normalize_region
from routing.regional_seed import wait_for_regional_seed

CONTAINER_ID = TestSettings.TEST_MULTI_PARTITION_PREFIX_PK_CONTAINER_ID

# Each number is a position in the account's region list (primary, secondary, other).
READ_ITEM_TEST_DATA = [
    ([0, 1], [], None, [0]),
    ([0, 1], [0], None, [1]),
    ([0, 1], [0, 1], None, [0]),
    ([0, 1], [2], None, [0]),
    ([0, 1], [], [0], [1]),
    ([0, 1], [0], [0], [1]),
    ([0, 1], [0, 1], [0], [1]),
    ([0, 1], [0], [0, 1], [0]),
    ([0, 1], [0, 1], [0, 1], [0]),
    ([0, 1], [0], [1], [0]),
    ([0, 1], [0, 1], [2], [0]),
    ([0, 1], [0, 1], [], [0]),
]


@pytest.fixture(scope="module")
def routing_order():
    # Upsert the item into the shared prefix-pk container created at session start.
    database_id = TestSettings.TEST_DATABASE_ID
    with clients.create_data_client() as writer:
        container = writer.get_database_client(database_id).get_container_client(CONTAINER_ID)
        container.upsert_item({"id": "doc1", "pk1": "value1", "pk2": "value2"})
        # The client has a connection handle once it has sent an item request.
        topology = _rust._debug_cached_account_regions(driver_handle(writer))
    assert topology is not None, "Excluded-location tests need the account's region list"
    writes, reads = topology
    assert writes, "The account has no writable region"
    primary = writes[0]
    secondary = next((region for region in reads if normalize_region(region) != normalize_region(primary)), None)
    assert secondary is not None, "Excluded-location tests require an account with at least two readable regions"
    # "other" is a location outside the two preferred locations.
    other = next(region for region in ("East US 2", "North Europe", "Japan East")
                 if normalize_region(region) not in {normalize_region(primary), normalize_region(secondary)})
    # With Microsoft Entra ID, conftest does not check this container, and the seed check never retries 403.
    wait_for_container_aad(database_id, CONTAINER_ID, regions=reads, targets=(primary, secondary),
                           key=["aad-readiness", "aad-readiness"])
    for target in (primary, secondary):
        wait_for_regional_seed(database_id, CONTAINER_ID, "doc1", ["value1", "value2"], regions=reads, target=target)
    yield database_id, (primary, secondary, other)


def resolve_case(test_data, regions):
    return tuple(None if group is None else [regions[index] for index in group] for group in test_data)


class ReadRoutingCapture:
    """Record one public read call. The request is sent once; nothing is replayed."""

    def __init__(self, monkeypatch, *, asynchronous=False):
        self.calls = []
        name = "read_item_async" if asynchronous else "read_item"
        function = getattr(_rust, name)

        def capture(handle, prepared, **kwargs):
            assert not kwargs.get("include_attempts"), "Disable attempt telemetry for routing capture"
            response, payload = function(handle, prepared, **kwargs, include_fault_diagnostics=True)
            self.calls.append((prepared, payload))
            return response

        async def capture_async(handle, prepared, **kwargs):
            assert not kwargs.get("include_attempts"), "Disable attempt telemetry for routing capture"
            response, payload = await function(handle, prepared, **kwargs, include_fault_diagnostics=True)
            self.calls.append((prepared, payload))
            return response

        monkeypatch.setattr(_rust, name, capture_async if asynchronous else capture)

    def assert_destination(self, database_id, request_exclusions, expected_locations):
        assert len(self.calls) == 1, "Expected exactly one read result"
        prepared, payload = self.calls[0]
        assert (prepared.container_link, prepared.item_id) == (f"dbs/{database_id}/colls/{CONTAINER_ID}", "doc1")
        expected_exclusions = None if request_exclusions is None else tuple(request_exclusions)
        assert prepared.settings.excluded_locations == expected_exclusions
        assert payload["result_status"] == 200
        records = data_plane_attempts(payload)
        for record in records:
            endpoint = urlsplit(record["endpoint"])
            assert endpoint.scheme == "https" and endpoint.hostname, "Missing read destination"
        assert {normalize_region(record["region"]) for record in records} == {
            normalize_region(region) for region in expected_locations
        }
        assert records[-1]["status"] == 200
