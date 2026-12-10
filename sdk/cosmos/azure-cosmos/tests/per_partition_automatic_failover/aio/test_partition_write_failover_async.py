# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Async client: per-partition automatic failover for writes."""

import pytest

from routing.partition_failover import exercise


@pytest.mark.asyncio
@pytest.mark.cosmosPerPartitionAutomaticFailover
@pytest.mark.cosmosAADPerPartitionAutomaticFailover
@pytest.mark.parametrize("status", [403, 503])
@pytest.mark.parametrize("exclude_secondary", [
    False,
    pytest.param(True, marks=pytest.mark.skip(
        reason="driver-gap: the first PPAF write retry honors client excluded_locations, so with the other region "
               "excluded it retries the failed primary; "
               "legacy PPAF ignores excluded regions because the service owns write-region routing")),
])
async def test_next_write_uses_failover_region_async(monkeypatch, status, exclude_secondary):
    """After a write to one partition fails with 403 or 503, later writes to it go to the other region."""
    await exercise(monkeypatch, asynchronous=True, policy="ppaf", operation="CreateItem",
                   status=status, check_isolation=False, exclude_secondary=exclude_secondary)


@pytest.mark.asyncio
@pytest.mark.cosmosPerPartitionAutomaticFailover
@pytest.mark.cosmosAADPerPartitionAutomaticFailover
@pytest.mark.parametrize("status", [403, 503])
@pytest.mark.skip(reason="driver-gap: after one partition's writes fail over, "
                         "writes for other partitions also move to the other region.")
async def test_write_failover_leaves_healthy_partition_at_home_async(monkeypatch, status):
    """After one partition fails over, writes to another partition stay in the original region."""
    await exercise(monkeypatch, asynchronous=True, policy="ppaf", operation="CreateItem", status=status)
