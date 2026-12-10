# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

import os

import pytest

import test_config
from azure.cosmos import CosmosClient as CosmosSyncClient

# Tests may pass _fault_injection_rules only when this is set and the package was built with test probes.
os.environ["COSMOS_ENABLE_FAULT_INJECTION"] = "1"

_PROBE_FUNCTIONS = (
    "_debug_fault_injection_rule_hit_count",
    "_debug_set_fault_injection_rule_enabled",
    "_debug_cached_account_regions",
)

cosmos_sync_client = None


def pytest_sessionstart(session):  # pylint: disable=unused-argument
    if os.environ.get("COSMOS_REQUIRE_TEST_PROBES") == "1":
        from azure.cosmos import _rust

        if not all(callable(getattr(_rust, name, None)) for name in _PROBE_FUNCTIONS):
            raise pytest.UsageError("This test lane requires a package built with --features test-probes.")


def pytest_collection_finish(session):
    """Create the shared database and containers, unless no selected test needs them.

    Unit tests (files named ``*_unit.py``) need no account. Gateway V2 tests create their own
    database, so the shared resources are skipped when only those tests are selected.
    """
    global cosmos_sync_client  # pylint: disable=global-statement
    if (
        session.config.option.collectonly
        or not session.items
        or all(
            item.path.name.endswith("_unit.py") or item.get_closest_marker("cosmosGatewayV2") is not None
            for item in session.items
        )
    ):
        return
    config = test_config.TestConfig
    cosmos_sync_client = CosmosSyncClient(config.host, config.masterKey)
    config.get_account_info()
    config.create_database_if_not_exist(cosmos_sync_client)
    config.create_single_partition_container_if_not_exist(cosmos_sync_client)
    config.create_multi_partition_container_if_not_exist(cosmos_sync_client)
    config.create_single_partition_prefix_pk_container_if_not_exist(cosmos_sync_client)
    config.create_multi_partition_prefix_pk_container_if_not_exist(cosmos_sync_client)


def pytest_sessionfinish(session, exitstatus):  # pylint: disable=unused-argument
    global cosmos_sync_client  # pylint: disable=global-statement
    client, cosmos_sync_client = cosmos_sync_client, None
    if client is not None:
        try:
            test_config.TestConfig.try_delete_database(client)
        finally:
            client.close()