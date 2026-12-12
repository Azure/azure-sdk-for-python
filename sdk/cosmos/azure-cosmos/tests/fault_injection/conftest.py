# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Fixtures for the fault-injection tests. Run them with --confcutdir=tests/fault_injection."""

import os

import pytest

from config import clients
from config.fault_resources import owned_target as owned_target  # pylint: disable=unused-import

# This folder can run with --confcutdir, which skips tests/conftest.py.
os.environ["COSMOS_ENABLE_FAULT_INJECTION"] = "1"


def pytest_addoption(parser):
    parser.addoption(
        "--regional-routing-worker", action="store_true",
        help="Internal: set by _regional_routing.isolate() when it starts a worker process",
    )


@pytest.fixture
def regional_target(request):
    """Database and container for one regional routing test.

    In the normal test run, create them and delete them afterwards. In the
    worker process, open the ones the parent created (their ids arrive in
    environment variables); the parent deletes them.
    """
    from fault_injection._regional_routing import emulator_endpoints

    endpoint = os.environ.get("ACCOUNT_HOST", "")
    emulator_endpoints(endpoint)  # Reject remote endpoints before creating anything.
    # The option is registered only when this folder's conftest loads at startup (as in the
    # worker). In a run started from the package folder, it is missing, which means "not a worker".
    if not request.config.getoption("--regional-routing-worker", default=False):
        yield request.getfixturevalue("owned_target")
        return
    database_id = os.environ["REGIONAL_ROUTING_DATABASE_ID"]
    container_id = os.environ["REGIONAL_ROUTING_CONTAINER_ID"]
    assert database_id.startswith("fault_create_") and container_id.startswith("orders_")
    with clients.create_fault_setup_client(endpoint, os.environ["ACCOUNT_KEY"]) as client:
        container = client.get_database_client(database_id).get_container_client(container_id)
        container.read()
        yield database_id, container
