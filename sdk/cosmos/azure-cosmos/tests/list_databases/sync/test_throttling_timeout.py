# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check that list_databases stops at its timeout while the service keeps throttling it."""

import unittest

import pytest

from azure.cosmos import _rust, exceptions
from common._operation_checks import run_operation
from config import clients
from list_databases._throttling_timeout import (
    assert_throttled_timeout,
    delayed_throttling_rule,
    driver_handle,
    snapshot,
)


@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosLong
@pytest.mark.cosmosAADCircuitBreaker
class TestCRUDOperations(unittest.TestCase):
    @pytest.mark.timeout(90)
    def test_timeout_on_throttling_error(self):
        rule = delayed_throttling_rule()
        with clients.create_data_client(
            read_consistency_strategy="Session",
            _fault_injection_rules=[rule],
        ) as client:
            # A first listing with the rule off connects the client and shows the account is reachable.
            run_operation(client, lambda: list(client.list_databases(timeout=10)))
            handle = driver_handle(client)
            assert snapshot(handle, rule["id"])[1] == 0
            _rust._debug_set_fault_injection_rule_enabled(handle, rule["id"], True)
            try:
                databases = client.list_databases(timeout=29)
                before = snapshot(handle, rule["id"])
                with self.assertRaises(exceptions.CosmosClientTimeoutError):
                    list(databases)
                assert_throttled_timeout(before, snapshot(handle, rule["id"]), 29)
            finally:
                _rust._debug_set_fault_injection_rule_enabled(handle, rule["id"], False)

            # With the rule off again, listing works and the rule is not hit.
            hits = snapshot(handle, rule["id"])[1]
            run_operation(client, lambda: list(client.list_databases(timeout=10)))
            assert snapshot(handle, rule["id"])[1] == hits


if __name__ == "__main__":
    unittest.main()
