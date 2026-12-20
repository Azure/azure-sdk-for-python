# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Container ``get_throughput`` returns the exact offer with its response headers and does not change the caller's options."""

from copy import deepcopy
import os
import uuid

import pytest

from azure.cosmos import CosmosClient, PartitionKey, ThroughputProperties
from common._operation_checks import run_operation
from common.throughput_fixtures import owned_database

pytestmark = [pytest.mark.cosmosEmulator]


def _key_client():
    return CosmosClient(os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"])


@pytest.fixture(scope="module")
def database_id():
    with _key_client() as client:
        with owned_database(client, "get_container_throughput_" + uuid.uuid4().hex) as db:
            db.create_container("manual", partition_key=PartitionKey(path="/pk"), offer_throughput=400)
            db.create_container(
                "autoscale", partition_key=PartitionKey(path="/pk"),
                offer_throughput=ThroughputProperties(auto_scale_max_throughput=5000, auto_scale_increment_percent=0),
            )
            yield db.id


@pytest.mark.parametrize("kind", ["manual", "autoscale"])
@pytest.mark.parametrize("warm", [False, True], ids=["cold", "warm"])
def test_get_container_throughput_returns_offer_fields_and_headers(database_id, kind, warm):
    """Manual 400 or autoscale 5000 (0 increment) comes back exactly with the response headers.

    The request options are not changed, and changing the returned headers does not change the result.
    """
    options = {"initialHeaders": {"x-ms-client-request-id": "container-throughput-check"}}
    original = deepcopy(options)

    with _key_client() as client:
        container = client.get_database_client(database_id).get_container_client(kind)
        if warm:
            container.read()
        result = run_operation(client, lambda: container.get_throughput(initial_headers=options["initialHeaders"]))

    assert options == original
    headers = result.get_response_headers()
    assert float(headers["x-ms-request-charge"]) > 0
    headers.clear()
    assert result.get_response_headers()["x-ms-activity-id"]
    assert result.properties["content"]
    if kind == "manual":
        assert result.offer_throughput == 400
        assert result.auto_scale_max_throughput is None
    else:
        assert result.offer_throughput is None
        assert result.auto_scale_max_throughput == 5000
        assert result.auto_scale_increment_percent == 0
