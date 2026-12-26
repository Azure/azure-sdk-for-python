# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check read hedging and query failover when hedging is disabled.

A hedged read sends a second request to another region when the first region is slow.
Point reads and queries with a complete partition key are hedged. Queries across
partitions and read_items calls that read several items from one physical partition
are not hedged, so those cases expect no second request.
"""
from contextlib import AsyncExitStack, asynccontextmanager
from time import monotonic

import pytest

from azure.core.exceptions import ServiceRequestError
from azure.cosmos import CosmosRuntime, _rust, exceptions
from config import clients, resources
from config.diagnostics import _client_handle
from config.settings import TestSettings, emulator_port
from fault_injection._regional_routing import (
    READ_REGION, WRITE_REGION, emulator_endpoints, mock_account, rules, topology, wait_topology_async,
)
from routing.partition_failover import _partition_keys

pytestmark = [pytest.mark.cosmosMultiRegion, pytest.mark.cosmosSdkFaultInjection]


@pytest.fixture(scope="module")
def readable_regions():
    if TestSettings.is_emulator:
        return [WRITE_REGION, READ_REGION, "Central US"]
    _, reads = resources.account_regions()
    regions = list(dict.fromkeys(reads))
    assert len(regions) >= 2, "Hedging needs two readable regions"
    return regions


@asynccontextmanager
async def _read_client(asynchronous, endpoint, **options):
    async with AsyncExitStack() as stack:
        if asynchronous:
            client = await stack.enter_async_context(clients.create_data_client_async_for_endpoint(
                endpoint, runtime=await CosmosRuntime.create_async(), **options))
        else:
            client = stack.enter_context(clients.create_data_client_for_endpoint(
                endpoint, runtime=CosmosRuntime.create(), **options))
        yield client


@asynccontextmanager
async def _regional_read(asynchronous, regions, operation, primary, alternate, **options):
    """Use live read regions or simulate one writable and three readable regions on the emulator."""
    endpoint = TestSettings.host
    container_id = TestSettings.TEST_SINGLE_PARTITION_CONTAINER_ID
    target = dict(operation_type=operation, container_id=container_id)
    faults = [
        dict(target, id="primary", region=regions[0], **primary),
        dict(target, id="alternate", region=regions[1], **alternate),
    ]
    if len(regions) >= 3:
        faults.append(dict(target, id="third", region=regions[2], status_code=412))
    if len(regions) > 3:
        options["excluded_locations"] = regions[3:]
    if TestSettings.is_emulator:
        endpoint, west = emulator_endpoints(endpoint)
        account = topology(mock_account(), endpoint, west, False)
        account["readableLocations"].append({
            "name": regions[2], "databaseAccountEndpoint": f"https://[::1]:{emulator_port(endpoint)}/",
        })
        faults.append(rules("reads", container_id, account)[0])
    async with _read_client(
        asynchronous, endpoint, preferred_locations=regions[:3], fault_rules=faults, **options
    ) as client:
        container = client.get_database_client(TestSettings.TEST_DATABASE_ID).get_container_client(container_id)
        if asynchronous:
            await container.read()
        else:
            container.read()
        if TestSettings.is_emulator:
            await wait_topology_async(client, "reads", False, readable_regions=regions)

        async def read(**kwargs):
            if operation == "ReadItem":
                result = container.read_item("a", partition_key="a", **kwargs)
                return await result if asynchronous else result
            rows = container.query_items("SELECT * FROM c", partition_key="a", **kwargs)
            items = [item async for item in rows] if asynchronous else list(rows)
            item, = items
            return item

        yield read, _client_handle(client)


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADMultiRegion
@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("operation", ["ReadItem", "QueryItem"])
class TestRegionalReadHedging:
    @pytest.mark.parametrize("client_strategy,request_enabled,exclude_alternate,hedged", [
        pytest.param(None, None, False, True, id="default"),
        pytest.param({"threshold_ms": 100}, None, False, True, id="inherit-threshold"),
        pytest.param(False, None, False, False, id="client-disabled"),
        pytest.param({"threshold_ms": 100}, False, False, False, id="disable-on-request"),
        pytest.param(False, True, False, True, id="enable-on-request"),
        pytest.param({"threshold_ms": 5000}, True, False, True, id="override-client-threshold"),
        pytest.param({"threshold_ms": 100}, None, True, False, id="exclude-alternate"),
    ])
    async def test_read_hedging_overrides(
        self, monkeypatch, asynchronous, readable_regions, operation, client_strategy, request_enabled,
        exclude_alternate, hedged,
    ):
        monkeypatch.delenv("AZURE_COSMOS_HEDGING_ENABLED", raising=False)
        client_options = {}
        if client_strategy is not None:
            client_options["availability_strategy"] = client_strategy
        options = {}
        if request_enabled is not None:
            options["availability_strategy"] = {"threshold_ms": 100} if request_enabled else False
        if exclude_alternate:
            options["excluded_locations"] = readable_regions[1:]

        # Both errors are terminal. Only a hedge can beat the slow primary response.
        primary = dict(status_code=400, delay_ms=4000 if client_strategy is None else 1500)
        alternate = dict(status_code=409, delay_ms=400)
        async with _regional_read(
            asynchronous, readable_regions, operation, primary, alternate, **client_options
        ) as (read, handle):
            with pytest.raises(exceptions.CosmosHttpResponseError) as caught:
                await read(**options)
            assert caught.value.status_code == (409 if hedged else 400)
            assert _rust._debug_fault_injection_rule_hit_count(handle, "primary") == 1
            assert _rust._debug_fault_injection_rule_hit_count(handle, "alternate") == int(hedged)
            if len(readable_regions) >= 3:
                assert _rust._debug_fault_injection_rule_hit_count(handle, "third") == 0
                # Make the third region the only eligible destination to prove its counter works.
                with pytest.raises(exceptions.CosmosHttpResponseError) as control:
                    await read(excluded_locations=readable_regions[:2] + readable_regions[3:])
                assert control.value.status_code == 412
                assert _rust._debug_fault_injection_rule_hit_count(handle, "third") == 1

    async def test_primary_success_survives_transient_hedge_failure(
        self, monkeypatch, asynchronous, readable_regions, operation
    ):
        monkeypatch.delenv("AZURE_COSMOS_HEDGING_ENABLED", raising=False)
        body = b'{"id":"a"}' if operation == "ReadItem" else b'{"Documents":[{"id":"a"}],"_count":1}'
        primary = dict(status_code=200, delay_ms=1500, response_body=body)
        alternate = dict(status_code=503)
        async with _regional_read(
            asynchronous, readable_regions, operation, primary, alternate, availability_strategy={"threshold_ms": 100}
        ) as (read, handle):
            assert (await read())["id"] == "a"
            assert _rust._debug_fault_injection_rule_hit_count(handle, "primary") == 1
            assert _rust._debug_fault_injection_rule_hit_count(handle, "alternate") == 1
            if len(readable_regions) >= 3:
                assert _rust._debug_fault_injection_rule_hit_count(handle, "third") == 0


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADMultiRegion
@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("all_down", [False, True], ids=["alternate-available", "all-eligible-down"])
async def test_query_failover_before_send(asynchronous, readable_regions, all_down):
    """With hedging off, a query that can't connect to the first region moves to the next eligible region.

    If every eligible region fails to connect, the query raises ServiceRequestError.
    Excluded regions are never tried.
    """
    primary = dict(error_type="ConnectionError")
    alternate = primary if all_down else dict(
        status_code=200, response_body=b'{"Documents":[{"id":"alternate"}],"_count":1}'
    )
    async with _regional_read(
        asynchronous, readable_regions, "QueryItem", primary, alternate, availability_strategy=False
    ) as (read, handle):
        excluded = readable_regions[2:]
        if all_down:
            with pytest.raises(ServiceRequestError) as caught:
                await read(excluded_locations=excluded)
            assert isinstance(caught.value.__cause__, _rust._DriverTransportError)
        else:
            assert await read(excluded_locations=excluded) == {"id": "alternate"}

        assert _rust._debug_fault_injection_rule_hit_count(handle, "primary") > 0
        assert _rust._debug_fault_injection_rule_hit_count(handle, "alternate") > 0
        if excluded:
            assert _rust._debug_fault_injection_rule_hit_count(handle, "third") == 0


@pytest.fixture(scope="module")
def read_targets():
    with clients.create_setup_client() as setup:
        container = setup.get_database_client(TestSettings.TEST_DATABASE_ID).get_container_client(
            TestSettings.TEST_MULTI_PARTITION_CONTAINER_ID
        )
        keys = _partition_keys(container)
        _, regions = _rust._debug_cached_account_regions(setup.client_connection.item_client._handle)
        assert len(set(regions)) >= 2, "The test account must have two readable regions"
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
    container_id = TestSettings.TEST_MULTI_PARTITION_CONTAINER_ID
    operation, hedged = CASES[case]
    point_read = case == "point-read"
    delay_ms = 5000
    target = dict(operation_type=operation, container_id=container_id)
    primary = dict(target, id="primary", region=regions[0], status_code=400, sub_status=32001, delay_ms=delay_ms)
    # A 400 is a final answer, so an alternate 400 wins the race if the call is hedged.
    alternate_response = (dict(status_code=200, response_body=b'{"id":"alternate"}') if point_read
                          else dict(status_code=400, sub_status=32002))
    alternate = dict(target, id="alternate", region=regions[1], **alternate_response)
    options = dict(preferred_locations=regions, fault_rules=[primary, alternate])
    strategy = {"threshold_ms": 100}

    async with _read_client(asynchronous, TestSettings.host, **options) as client:
        container = client.get_database_client(TestSettings.TEST_DATABASE_ID).get_container_client(container_id)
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
                             else {})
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
