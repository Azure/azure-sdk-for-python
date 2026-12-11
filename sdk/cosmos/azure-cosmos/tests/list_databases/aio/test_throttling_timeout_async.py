# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check that async list_databases stops at its timeout while the service keeps throttling it."""

import unittest

import pytest

from azure.cosmos import _rust, exceptions
from common._operation_checks import run_operation_async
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
class TestCRUDOperationsAsync(unittest.IsolatedAsyncioTestCase):
    @pytest.mark.timeout(90)
    async def test_timeout_on_throttling_error_async(self):
        rule = delayed_throttling_rule()
        async with clients.create_data_client_async(_fault_injection_rules=[rule]) as client:

            async def list_without_fault():
                return [database async for database in client.list_databases(timeout=10)]

            # A first listing with the rule off connects the client and shows the account is reachable.
            await run_operation_async(client, list_without_fault)
            handle = driver_handle(client)
            assert snapshot(handle, rule["id"])[1] == 0
            _rust._debug_set_fault_injection_rule_enabled(handle, rule["id"], True)
            try:
                databases = client.list_databases(timeout=12)
                before = snapshot(handle, rule["id"])
                with self.assertRaises(exceptions.CosmosClientTimeoutError):
                    _ = [database async for database in databases]
                assert_throttled_timeout(before, snapshot(handle, rule["id"]), 12)
            finally:
                _rust._debug_set_fault_injection_rule_enabled(handle, rule["id"], False)

            # With the rule off again, listing works and the rule is not hit.
            hits = snapshot(handle, rule["id"])[1]
            await run_operation_async(client, list_without_fault)
            assert snapshot(handle, rule["id"])[1] == hits


if __name__ == "__main__":
    unittest.main()
