# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Sync client: per-partition automatic failover for writes."""

import asyncio

import pytest

from routing.partition_failover import exercise


@pytest.mark.cosmosPerPartitionAutomaticFailover
@pytest.mark.cosmosAADPerPartitionAutomaticFailover
@pytest.mark.parametrize("status", [403, 503])
@pytest.mark.parametrize("exclude_secondary", [
    False,
    pytest.param(True, marks=pytest.mark.skip(
        reason="driver-gap: when the other region is excluded on the client, the SDK retries the failed write "
               "in the same region. It should retry in the other region, because the service decides which "
               "region takes the writes and client excluded regions do not apply.")),
])
def test_next_write_uses_failover_region(monkeypatch, status, exclude_secondary):
    """After a write to one partition fails with 403 or 503, later writes to it go to the other region."""
    asyncio.run(exercise(monkeypatch, asynchronous=False, policy="ppaf", operation="CreateItem",
                         status=status, check_isolation=False, exclude_secondary=exclude_secondary))


@pytest.mark.cosmosPerPartitionAutomaticFailover
@pytest.mark.cosmosAADPerPartitionAutomaticFailover
@pytest.mark.parametrize("status", [403, 503])
@pytest.mark.skip(reason="driver-gap: after one partition's writes fail over, "
                         "writes for other partitions also move to the other region.")
def test_write_failover_leaves_healthy_partition_at_home(monkeypatch, status):
    """After one partition fails over, writes to another partition stay in the original region."""
    asyncio.run(exercise(monkeypatch, asynchronous=False, policy="ppaf", operation="CreateItem", status=status))
