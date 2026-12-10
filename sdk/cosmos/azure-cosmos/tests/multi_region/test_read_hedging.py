# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check which reads are hedged.

A hedged read sends a second request to another region when the first region is slow.
Point reads and queries with a complete partition key are hedged. Queries across
partitions and read_items calls that read several items from one physical partition
are not hedged, so those cases expect no second request.
"""
from contextlib import AsyncExitStack
from time import monotonic

import pytest

from azure.cosmos import CosmosRuntime, _rust, exceptions
from test_config import TestConfig
from routing.partition_failover import _partition_keys

pytestmark = [pytest.mark.cosmosMultiRegion, pytest.mark.cosmosAADMultiRegion,
              pytest.mark.skipif(TestConfig.is_emulator, reason="Requires a live multi-region account")]


@pytest.fixture(scope="module")
def read_targets():
    with TestConfig.create_data_client() as setup:
        container = setup.get_database_client(TestConfig.TEST_DATABASE_ID).get_container_client(
            TestConfig.TEST_MULTI_PARTITION_CONTAINER_ID
        )
        keys = _partition_keys(container)
        _, regions = _rust._debug_cached_account_regions(setup.client_connection.item_client._handle)
        assert len(set(regions)) >= 2, "This lane must provide two readable regions"
        return regions[:2], keys


# Each case: the request type the fault rules match, and whether the call is hedged.
# A read_items range that holds one requested item is read as a point read, so it is hedged.
CASES = {
    "point-read": ("ReadItem", True),
    "single-partition-query": ("QueryItem", True),
    "read-items-one-per-range": ("ReadItem", True),
    "cross-partition-query": ("QueryItem", False),
    "read-items-one-key": ("QueryItem", False),
    "read-items-two-ranges": ("QueryItem", False),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("case", list(CASES))
async def test_per_call_read_hedging(read_targets, asynchronous, case):
    regions, (key, other_key) = read_targets
    container_id = TestConfig.TEST_MULTI_PARTITION_CONTAINER_ID
    operation, hedged = CASES[case]
    point_read = case == "point-read"
    delay_ms = 5000
    target = dict(operation_type=operation, container_id=container_id)
    primary = dict(target, id="primary", region=regions[0], status_code=400, sub_status=32001, delay_ms=delay_ms)
    # A 400 is a final answer, so an alternate 400 wins the race if the call is hedged.
    alternate_response = (dict(status_code=200, response_body=b'{"id":"alternate"}') if point_read
                          else dict(status_code=400, sub_status=32002))
    alternate = dict(target, id="alternate", region=regions[1], **alternate_response)
    options = dict(preferred_locations=regions, _fault_injection_rules=[primary, alternate])
    strategy = {"threshold_ms": 100}

    async with AsyncExitStack() as stack:
        if asynchronous:
            client = await stack.enter_async_context(TestConfig.create_data_client_async(
                runtime=await CosmosRuntime.create_async(), **options))
        else:
            client = stack.enter_context(TestConfig.create_data_client(runtime=CosmosRuntime.create(), **options))
        container = client.get_database_client(TestConfig.TEST_DATABASE_ID).get_container_client(container_id)
        ranges = container.read_feed_ranges()
        assert len([feed_range async for feed_range in ranges] if asynchronous else list(ranges)) >= 2
        handle = client.client_connection.item_client._handle

        started = monotonic()
        if point_read:
            result = container.read_item("alternate", partition_key=key, availability_strategy=strategy)
            item = await result if asynchronous else result
            assert item["id"] == "alternate"
        else:
            with pytest.raises(exceptions.CosmosHttpResponseError) as caught:
                if case in ("single-partition-query", "cross-partition-query"):
                    scope = (dict(partition_key=key) if case == "single-partition-query"
                             else dict(enable_cross_partition_query=True))
                    rows = container.query_items("SELECT * FROM c", availability_strategy=strategy, **scope)
                    if asynchronous:
                        async for _ in rows:
                            pass
                    else:
                        list(rows)
                else:
                    if case == "read-items-one-per-range":
                        # One item in each of two ranges, so each range is read as a point read.
                        pairs = [("a", key), ("c", other_key)]
                    else:
                        # Two items per range are read with one query, not as point reads.
                        pairs = [("a", key), ("b", key)]
                        if case == "read-items-two-ranges":
                            pairs.extend([("c", other_key), ("d", other_key)])
                    result = container.read_items(pairs, availability_strategy=strategy)
                    if asynchronous:
                        await result
            expected = (400, 32002) if hedged else (400, 32001)
            assert (caught.value.status_code, caught.value.sub_status) == expected

        assert _rust._debug_fault_injection_rule_hit_count(handle, "primary") > 0
        alternate_hits = _rust._debug_fault_injection_rule_hit_count(handle, "alternate")
        if hedged:
            assert alternate_hits > 0
            assert monotonic() - started < delay_ms / 1000, "Alternate did not win before the primary responded"
        else:
            assert alternate_hits == 0
