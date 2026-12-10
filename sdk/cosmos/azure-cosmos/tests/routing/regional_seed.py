# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Wait for a test-owned seed to be readable before measuring regional routing."""

import time

from azure.cosmos.exceptions import CosmosHttpResponseError
from test_config import TestConfig


def wait_for_regional_seed(database_id, container_id, item_id, key, *, regions, target):
    with TestConfig.create_data_client(
        preferred_locations=[target], excluded_locations=[region for region in regions if region != target],
    ) as client:
        container = client.get_database_client(database_id).get_container_client(container_id)
        deadline = time.monotonic() + 60
        while True:
            try:
                item = container.read_item(item_id, partition_key=key, timeout=max(deadline - time.monotonic(), 1))
            except CosmosHttpResponseError as error:
                # Only a missing seed or collection-not-yet-available response
                # is replication evidence. Never retry a credential or RBAC failure.
                remaining = deadline - time.monotonic()
                if error.status_code != 404 or error.sub_status not in (None, 0, 1013) or remaining <= 1:
                    raise
                time.sleep(1)
            else:
                assert item["id"] == item_id
                return
