# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Regional outage contracts using simulated topology and real emulator storage."""

import asyncio
import copy
import os
import time
import uuid

import pytest
from azure.core.exceptions import ServiceRequestError, ServiceResponseError
from azure.cosmos import ConnectionPoolOptions, CosmosClient, CosmosRuntime, _rust, exceptions
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from config.clients import create_test_client
from config.diagnostics import _extension_operation_count, fault_rule_hit_count
from fault_injection._delayed_create import assert_route, emit
from _fault_evidence import assert_fields, capture_attempts, driver_handle
from fault_injection._regional_routing import (
    READ_REGION,
    WRITE_REGION,
    READ_SECONDS,
    TIMEOUT,
    assert_destination,
    emulator_endpoints,
    endpoint_identity,
    mock_account,
    rules,
    topology,
    wait_topology,
    wait_topology_async,
)

CASES = ("read-down", "read-envoy", "mwr-down", "all-reads-down", "all-down")

# How many failures the client allows before later requests of that kind start in another region.
FAILURES_BEFORE_MOVE = {"read": 10, "write": 5}

# Short failures in the preferred region, and the operations that should then start in the other region.
RECOVERY_CASES = {
    # The client reconnects once in the same region, so it takes two failures to move.
    "connection-errors": (
        {"operation_type": "UpsertItem", "error_type": "ConnectionError", "hit_limit": 2},
        {"upsert_item", "read_item"},
    ),
    "write-timeouts": (
        {"operation_type": "UpsertItem", "status_code": 408, "hit_limit": FAILURES_BEFORE_MOVE["write"]},
        {"upsert_item"},
    ),
    "read-timeouts": (
        {"operation_type": "ReadItem", "status_code": 408, "hit_limit": FAILURES_BEFORE_MOVE["read"]},
        {"read_item"},
    ),
}


def outage_rules(case, prefix, container_id, write_endpoint, read_endpoint, inject):
    if case not in CASES:
        raise ValueError(f"Unknown regional outage case: {case}")
    multi_write = case in ("mwr-down", "all-down")
    account = topology(mock_account(), write_endpoint, read_endpoint, False)
    if multi_write:
        account["writableLocations"] = copy.deepcopy(account["readableLocations"])
        account["enableMultipleWriteLocations"] = True
    configured = rules(prefix, container_id, account)
    if multi_write:
        configured = configured[:1]
    else:
        configured.append({**configured[1], "id": prefix + "-upsert-guard", "operation_type": "UpsertItem"})
    regions = (
        (WRITE_REGION, READ_REGION)
        if case in ("all-reads-down", "all-down")
        else (WRITE_REGION,) if multi_write else (READ_REGION,)
    )
    operations = ("UpsertItem", "ReadItem") if multi_write else ("ReadItem",)
    for region in regions:
        for operation in operations:
            outcome = (
                {"status_code": 502, "delay_ms": 500}
                if case == "read-envoy"
                else {
                    "error_type": "ConnectionError",
                }
            )
            configured.append(
                {
                    "id": f"{prefix}-outage-{region}-{operation}",
                    "operation_type": operation,
                    "region": region,
                    "container_id": container_id,
                    "probability": 1.0 if inject else 0.0,
                    "hit_limit": None,
                    **outcome,
                }
            )
    return configured


def assert_fault_evidence(configured, counts, attempts, inject):
    outages = [rule for rule in configured if "-outage-" in rule["id"]]
    for rule in configured[1:]:
        rule_id = rule["id"]
        applied = sum(
            evaluation["rule_id"] == rule_id and evaluation["applied"]
            for attempt in attempts
            for evaluation in attempt["evaluations"]
        )
        assert counts[rule_id] == applied, f"Missing attempt evidence for {rule_id}"
        if "-outage-" not in rule_id or not inject:
            assert applied == 0, f"Unexpected fault application: {rule_id}"
    if inject:
        for region in {rule["region"] for rule in outages}:
            assert (
                sum(counts[rule["id"]] for rule in outages if rule["region"] == region) > 0
            ), f"The outage in {region} was not exercised"


class RouteHistory:
    """Check where one client's requests go when the test does not take a region down.

    The first request must start in the preferred region. A request may move to the
    other region only after a failure that explains the move. The client also
    remembers failures, so later requests may start in the other region:

    - If it could not connect to a region, reads and writes both avoid that region.
    - If a region was reached but requests to it kept failing, only that kind of
      request moves: writes after 5 failures, reads after 10. One timeout is not enough.
    """

    def __init__(self):
        self.unreachable = set()
        self.failures = {"read": 0, "write": 0}
        self.moved = set()

    def check(self, operation, records, preferred, alternate=None):
        assert records, "No item-request attempts"
        kind = "read" if operation == "read_item" else "write"
        first = endpoint_identity(preferred)
        allowed = {first} if alternate is None else {first, endpoint_identity(alternate)}
        start = endpoint_identity(records[0]["endpoint"])
        if start != first:
            assert start in allowed and (
                first in self.unreachable or self.failures[kind] >= FAILURES_BEFORE_MOVE[kind]
            ), "Wrong initial item-attempt destination"
            self.moved.add(operation)
        assert records[-1]["status"] in (200, 201), "Expected a successful final attempt"
        for previous, current in zip(records, records[1:]):
            self._check_retry(kind, previous, current, allowed)

    def _check_retry(self, kind, previous, current, allowed):
        status, sub_status = previous["status"], previous["sub_status"]
        # A service timeout can trigger failover. A client deadline, partition refresh
        # or ordinary throttle is not evidence for switching regions.
        can_switch = (
            (status == 408 and sub_status != 20008)
            or (status == 410 and sub_status not in (1002, 1007, 1008))
            or 500 <= status < 600
            or (status, sub_status) in ((403, 3), (403, 1008), (404, 1002), (429, 3092))
        )
        assert can_switch or status in (410, 429, 449), f"Unexpected retry after {status}/{sub_status}"
        source, target = endpoint_identity(previous["endpoint"]), endpoint_identity(current["endpoint"])
        if target == source:
            return
        assert can_switch, f"Unexpected region switch after {status}/{sub_status}"
        assert target in allowed, "Unexpected failover destination"
        if previous["request_sent"] == "not_sent":
            self.unreachable.add(source)
        elif (status, sub_status) != (404, 1002):  # The region is healthy but has not received the write yet.
            self.failures[kind] += 1


async def exercise(request, regional_target, monkeypatch, case, inject, *, asynchronous, recovery=None):
    from fault_injection._regional_routing import isolate

    if isolate(request, regional_target):
        return
    database_id, observer = regional_target
    write_endpoint, read_endpoint = emulator_endpoints(os.environ["ACCOUNT_HOST"])
    prefix = "region-down-" + uuid.uuid4().hex
    configured = outage_rules(case, prefix, observer.id, write_endpoint, read_endpoint, inject)
    multi_write = case in ("mwr-down", "all-down")
    recovery_rules, expected_moves = [], set()
    if recovery is not None:
        assert multi_write and not inject, "Recovery cases need two write regions and no outage"
        fault, expected_moves = RECOVERY_CASES[recovery]
        recovery_rules = [{
            "id": prefix + "-recovery", "region": WRITE_REGION, "container_id": observer.id,
            "probability": 1.0, **fault,
        }]
    client_type = AsyncCosmosClient if asynchronous else CosmosClient
    runtime = None
    if multi_write and not inject:
        # The control checks the preferred region. Give the emulator the full operation
        # budget so a shorter HTTP timeout does not trigger an unrelated failover.
        pool = ConnectionPoolOptions(data_http_request_timeout=TIMEOUT)
        runtime = (
            await CosmosRuntime.create_async(connection_pool=pool)
            if asynchronous else CosmosRuntime.create(connection_pool=pool)
        )
    client = create_test_client(
        client_type,
        write_endpoint,
        os.environ["ACCOUNT_KEY"],
        runtime=runtime,
        read_consistency_strategy="Session",
        preferred_locations=[WRITE_REGION, READ_REGION] if multi_write else [READ_REGION, WRITE_REGION],
        timeout=TIMEOUT,
        # With hedging on, a second copy of the read may be sent, so the SDK cannot
        # report that the request was never sent. Turn it off for these checks.
        availability_strategy=False,
        # The first matching rule is used, so the planned failures come before the unused outage rules.
        fault_rules=recovery_rules + configured,
    )

    async def invoke(function, *args, **kwargs):
        return await function(*args, **kwargs) if asynchronous else function(*args, **kwargs)

    item_id = uuid.uuid4().hex
    item = {"id": item_id, "pk": item_id, "name": "sample document", "key": "value"}
    records, attempts = [], []
    history = RouteHistory()
    try:
        container = client.get_database_client(database_id).get_container_client(observer.id)
        if asynchronous:
            await client.__aenter__()
            # One call creates the connection whose item requests are recorded.
            await container.read(timeout=TIMEOUT)
            await wait_topology_async(client, prefix, False, multi_write=multi_write)
        else:
            client.__enter__()
            container.read(timeout=TIMEOUT)
            wait_topology(client, prefix, False, multi_write=multi_write)
        capture_attempts(monkeypatch, records, asynchronous, driver_handle(client))
        await invoke(container.read, timeout=TIMEOUT)
        assert all(fault_rule_hit_count(client, rule["id"]) == 0 for rule in configured[1:])

        async def measured(operation, *args, **kwargs):
            records.clear()
            before = _extension_operation_count()
            started = time.monotonic()
            error, returned = None, None
            try:
                returned = await invoke(getattr(container, operation), *args, timeout=TIMEOUT, **kwargs)
            except (ServiceRequestError, ServiceResponseError, exceptions.CosmosHttpResponseError) as caught:
                error = caught
            elapsed = time.monotonic() - started
            assert_route(before, _extension_operation_count())
            assert records, "No attempt details were recorded"
            attempts.extend(records)
            emit(
                "regional_outage_operation",
                case=case,
                inject=inject,
                asynchronous=asynchronous,
                operation=operation,
                elapsed=elapsed,
                error_type=None if error is None else type(error).__name__,
                error=str(error),
                attempts=records,
            )
            return returned, error, elapsed

        def success(operation, returned, error, destination, alternate=None):
            assert error is None, f"Expected failover success, got {error!r}"
            assert_fields(returned, item)
            if not inject:
                history.check(operation, records, destination, alternate)
                return
            successful = [record for record in records if record["status"] in (200, 201)]
            assert successful, "No successful service attempt"
            for record in successful:
                assert_destination([record], destination, record["status"])

        if case in ("read-down", "read-envoy"):
            returned, error, _ = await measured("create_item", item, no_response=False)
            success("create_item", returned, error, write_endpoint)
        elif case == "all-reads-down":
            returned, error, _ = await measured("upsert_item", item, no_response=False)
            success("upsert_item", returned, error, write_endpoint)

        if inject and case in ("all-down", "all-reads-down"):
            operation = "upsert_item" if multi_write else "read_item"
            args = (item,) if multi_write else (item_id,)
            kwargs = {} if multi_write else {"partition_key": item_id}
            returned, error, elapsed = await measured(operation, *args, **kwargs)
            assert returned is None
            assert isinstance(error, ServiceRequestError), f"Expected a failure before sending, got {error!r}"
            assert isinstance(error.__cause__, _rust._DriverTransportError), "The original transport error was not kept as the cause"
            assert elapsed < TIMEOUT, "An operation deadline must not stand in for exhausted regions"
        else:
            start, reads = time.monotonic(), 0
            # A recovery case also needs enough requests to see where they start after the failures.
            minimum = recovery_rules[0]["hit_limit"] + 2 if recovery_rules else 1
            while time.monotonic() - start < READ_SECONDS or reads < minimum:
                if multi_write:
                    returned, error, _ = await measured("upsert_item", item, no_response=False)
                    destination = read_endpoint if inject else write_endpoint
                    success("upsert_item", returned, error, destination, read_endpoint)
                returned, error, _ = await measured("read_item", item_id, partition_key=item_id)
                destination = (
                    (read_endpoint if inject else write_endpoint)
                    if multi_write
                    else (write_endpoint if inject else read_endpoint)
                )
                success("read_item", returned, error, destination, read_endpoint if multi_write else write_endpoint)
                reads += 1
                await asyncio.sleep(0.02)
            assert reads > 0
            emit("regional_outage_read_window", reads=reads, elapsed=time.monotonic() - start)

        counts = {
            rule["id"]: fault_rule_hit_count(client, rule["id"]) for rule in configured[1:]
        }
        assert_fault_evidence(configured, counts, attempts, inject)
        if recovery_rules:
            assert fault_rule_hit_count(client, recovery_rules[0]["id"]) > 0, "No planned failure happened"
            # A real failure can move the other kind of request too. RouteHistory rejects any unexplained move.
            assert expected_moves <= history.moved, "Later requests did not start in the other region"
        if inject and case == "all-down":
            with pytest.raises(exceptions.CosmosResourceNotFoundError) as absent:
                observer.read_item(item_id, partition_key=item_id)
            assert absent.value.status_code == 404
        else:
            assert_fields(observer.read_item(item_id, partition_key=item_id), item)
        emit("regional_outage_result", case=case, inject=inject, asynchronous=asynchronous, hits=counts)
    finally:
        await invoke(client.close)
