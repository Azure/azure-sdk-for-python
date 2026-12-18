# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Async client: the per-partition circuit breaker moves only the failing partition."""

import pytest

from routing.partition_failover import exercise


@pytest.mark.asyncio
@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosAADCircuitBreaker
@pytest.mark.parametrize("operation", ["ReadItem", "CreateItem"])
async def test_circuit_opens_only_for_the_failing_partition_async(monkeypatch, operation):
    """On a multi-write account, repeated failures in one partition move only its requests to
    another region, and they move back once the failures stop.
    """
    await exercise(monkeypatch, asynchronous=True, policy="ppcb", operation=operation, multi_write=True)


@pytest.mark.asyncio
@pytest.mark.cosmosCircuitBreakerMultiRegion
@pytest.mark.cosmosAADCircuitBreakerMultiRegion
async def test_single_write_read_circuit_isolates_failing_partition_async(monkeypatch):
    """On a single-write account, repeated read failures in one partition move only its reads to another region."""
    await exercise(monkeypatch, asynchronous=True, policy="ppcb", operation="ReadItem")
