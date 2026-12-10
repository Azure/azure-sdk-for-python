# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check that async create_database_if_not_exists stops with a timeout error when the
service is slow or keeps throttling the request.

Fault injection rules make the service seem slow or throttled.
"""

import unittest

import pytest

from azure.cosmos import _rust, exceptions
from azure.cosmos.aio import CosmosClient
from list_databases._throttling_timeout import (
    assert_throttled_timeout,
    delayed_throttling_rule,
    driver_handle,
    snapshot,
)
from test_config import TestConfig


@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosLong
@pytest.mark.cosmosAADCircuitBreaker
class TestCRUDOperationsAsync(unittest.IsolatedAsyncioTestCase):
    @pytest.mark.timeout(60)
    async def test_timeout_on_read_operation_async(self):
        await self._exercise_timeout(timeout=2, throttled=False)

    @pytest.mark.timeout(90)
    async def test_throttled_operation_timeout_async(self):
        await self._exercise_timeout(timeout=20, throttled=True)

    async def _exercise_timeout(self, *, timeout, throttled):
        rule = delayed_throttling_rule()
        # Only slow down requests for this test run's database. The rule matches
        # any request whose address contains this text.
        rule["container_id"] = TestConfig.TEST_DATABASE_ID
        if not throttled:
            # Wait without ever answering, as if the network stopped responding.
            del rule["status_code"]
            rule["error_type"] = "ResponseTimeout"

        # Use the account key even when the test run otherwise signs in with Microsoft
        # Entra ID, because Entra ID sign-in cannot create databases.
        async with CosmosClient(
            TestConfig.host,
            TestConfig.masterKey,
            read_consistency_strategy="Session",
            _fault_injection_rules=[rule],
        ) as client:

            # Run the call with the rule off before and after the timed-out call, to check
            # that the database is reachable and that the rule is not hit while it is off.
            async def create_without_fault():
                database = await client.create_database_if_not_exists(TestConfig.TEST_DATABASE_ID, timeout=10)
                assert database.id == TestConfig.TEST_DATABASE_ID

            await create_without_fault()
            handle = driver_handle(client)
            assert snapshot(handle, rule["id"])[1] == 0
            _rust._debug_set_fault_injection_rule_enabled(handle, rule["id"], True)
            try:
                before = snapshot(handle, rule["id"])
                with self.assertRaises(exceptions.CosmosClientTimeoutError):
                    await client.create_database_if_not_exists(TestConfig.TEST_DATABASE_ID, timeout=timeout)
                after = snapshot(handle, rule["id"])
            finally:
                _rust._debug_set_fault_injection_rule_enabled(handle, rule["id"], False)

            if throttled:
                assert_throttled_timeout(before, after, timeout)
            else:
                assert after[1] > before[1], "The read-timeout fault did not apply"
                assert timeout - 0.5 <= after[0] - before[0] < rule["delay_ms"] / 1000

            await create_without_fault()
            assert snapshot(handle, rule["id"])[1] == after[1]


if __name__ == "__main__":
    unittest.main()