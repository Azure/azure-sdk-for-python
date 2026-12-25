# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

import unittest

import pytest

import azure.cosmos.exceptions as exceptions
from _failover_test_gateway import failover_gateway
from azure.cosmos.aio import CosmosClient


def error_codes():
    return [408, 500, 502, 503]


@pytest.mark.cosmosEmulator
@pytest.mark.asyncio
class TestTimeoutRetryPolicyAsync:
    @pytest.mark.parametrize("error_code", error_codes())
    async def test_cross_region_retry_async(self, error_code):
        with failover_gateway(error_code) as (options, attempts, item):
            async with CosmosClient(**options) as client:
                container = client.get_database_client("db").get_container_client("coll")
                assert await container.read_item(item["id"], item["pk"], timeout=10) == item
            assert attempts == [("East US", error_code), ("West US", 200)]

    @pytest.mark.parametrize("error_code", error_codes())
    async def test_timeout_failover_retry_policy_for_read_failure_async(self, error_code):
        with failover_gateway(error_code, always_fail=True) as (options, attempts, item):
            async with CosmosClient(**options) as client:
                container = client.get_database_client("db").get_container_client("coll")
                with pytest.raises(exceptions.CosmosHttpResponseError, match="injected read fault") as err:
                    await container.read_item(item["id"], item["pk"], timeout=10)
            assert err.value.status_code == error_code
            assert attempts[:2] == [("East US", error_code), ("West US", error_code)]

    @pytest.mark.parametrize("error_code", error_codes())
    async def test_timeout_failover_retry_policy_for_write_failure_async(self, error_code):
        # The write is retried. The account has one write region, so every attempt goes to East US
        # and the read-only region, West US, is never used.
        with failover_gateway(error_code, always_fail=True) as (options, attempts, _):
            async with CosmosClient(**options) as client:
                container = client.get_database_client("db").get_container_client("coll")
                with pytest.raises(exceptions.CosmosHttpResponseError, match="injected write fault") as err:
                    await container.create_item({"id": "new_item", "pk": "pk"}, timeout=10)
            assert err.value.status_code == error_code
            assert len(attempts) > 1
            assert all(attempt == ("East US", error_code) for attempt in attempts)


if __name__ == '__main__':
    unittest.main()
