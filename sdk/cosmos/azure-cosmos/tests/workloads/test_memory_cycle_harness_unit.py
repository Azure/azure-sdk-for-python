# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Tests for the memory cycle workload in `tests/workloads/memory_cycle_harness.py` (no
network).

The workload repeatedly creates and deletes a fixed set of test items with one
client, while recording memory and CPU use. These tests use a fake client and
container to check that the workload stays within its limits, always cleans up its
own items, never touches other items, and never reports a completed run after a
failure. They do not judge whether memory leaks.
"""

import asyncio
import importlib
from pathlib import Path

import pytest


@pytest.fixture
def harness(monkeypatch):
    """Import the workload module from `tests/workloads`."""
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "workloads"))
    return importlib.import_module("memory_cycle_harness")


def configuration(harness, **changes):
    """Return a small, valid workload configuration, with any values in `changes`
    replaced.
    """
    values = dict(
        namespace="a" * 32, partition_key="/customerId", pool_size=4, cycles=3,
        concurrency=2, idle_seconds=0.001, sample_seconds=0.1,
        max_seconds=5, max_rss_bytes=16 * 1024**3, operation_timeout=1,
    )
    return harness.CycleConfig(**{**values, **changes})


class Result(dict):
    """A fake item result that exposes its response headers like the SDK's CosmosDict."""
    def __init__(self, body, headers):
        super().__init__(body)
        self._headers = headers

    def get_response_headers(self):
        return self._headers


class Container:
    """A fake container that keeps items in memory.

    It starts with one unrelated item that the workload must never touch. It records
    every create and delete, how many creates run at once, and the most test items
    stored at one time. Creates can be made to fail or hang, and cleanup deletes
    must send the item's current etag.
    """
    def __init__(self, path="/customerId", fail_create=False, stall=False):
        self.path = path
        self.rows = {"unrelated": {"id": "unrelated", "customerId": "old-js-data"}}
        self.fail_create = fail_create
        self.stall = stall
        self.created = []
        self.deleted = []
        self.active = 0
        self.peak = 0
        self.max_owned = 0

    async def read(self):
        return {"partitionKey": {"paths": [self.path]}}

    def query_items(self, _, parameters, **kwargs):
        prefix = parameters[0]["value"]

        async def rows():
            for item in list(self.rows.values()):
                if item["id"].startswith(prefix):
                    yield dict(item)
        return rows()

    async def create_item(self, item, charge="5"):
        self.active += 1
        self.peak = max(self.peak, self.active)
        try:
            await asyncio.sleep(0)
            self.rows[item["id"]] = {**item, "_etag": "etag"}
            self.created.append(item["id"])
            self.max_owned = max(self.max_owned, len(self.rows) - 1)
            if self.fail_create:
                raise RuntimeError("ambiguous create failure")
            if self.stall:
                await asyncio.sleep(10)
            return Result(item, {"x-ms-request-charge": charge} if charge is not None else {})
        finally:
            self.active -= 1

    async def delete_item(self, item, partition_key, **kwargs):
        assert self.rows[item][self.path[1:]] == partition_key
        if "etag" in kwargs:
            # Cleanup deletes only the body this run wrote.
            assert kwargs["etag"] == self.rows[item]["_etag"]
            assert "match_condition" in kwargs
        del self.rows[item]
        self.deleted.append(item)
        return Result({}, {"x-ms-request-charge": "7"})


class Client:
    """A fake async client that counts how many times it is opened and closed."""
    def __init__(self, container):
        self.container = container
        self.entries = 0
        self.exits = 0

    async def __aenter__(self):
        self.entries += 1
        return self

    async def __aexit__(self, *_):
        self.exits += 1

    def get_database_client(self, _):
        return self

    def get_container_client(self, _):
        return self.container


@pytest.mark.parametrize("partition", ["/id", "/customerId"])
def test_cycles_reuse_a_fixed_item_pool_and_one_client(harness, partition):
    """A normal run uses one client for the whole run and never stores more test items
    than the pool size. Each cycle creates and then deletes the same items, with no
    more operations at once than the configured concurrency. The run records the
    count and request charge of each phase, leaves the unrelated item alone, and
    marks memory as not evaluated.
    """
    config = configuration(harness, partition_key=partition)
    container = Container(partition)
    client = Client(container)
    rows = []
    asyncio.run(harness.run_memory_cycles(client, "db", "container", config, rows.append))
    assert client.entries == client.exits == 1
    assert container.max_owned == config.pool_size
    assert len(set(container.created)) == config.pool_size
    assert len(container.created) == len(container.deleted) == config.pool_size * config.cycles
    assert container.peak == config.concurrency
    assert list(container.rows) == ["unrelated"]
    ends = [row for row in rows if row["record_type"] == "phase_end"]
    assert [(row["phase"], row["completed"], row["request_charge"]) for row in ends] == [
        ("create", 4, 20), ("delete", 4, 28), ("idle", 0, 0)
    ] * 3
    assert rows[-1]["memory_verdict"] == "not_evaluated"
    assert len({row["pid"] for row in rows}) == 1


@pytest.mark.parametrize("mode", ["wrong_partition", "occupied"])
def test_start_checks_refuse_to_run_without_writing(harness, mode):
    """If the container's partition key is not the expected one, or test items from an
    earlier run are still there, the run stops with `ValueError` before writing
    anything. The client is still closed.
    """
    config = configuration(harness)
    container = Container("/id" if mode == "wrong_partition" else "/customerId")
    if mode == "occupied":
        container.rows[config.item(0)["id"]] = config.item(0)
    client = Client(container)
    with pytest.raises(ValueError):
        asyncio.run(harness.run_memory_cycles(client, "db", "container", config, lambda _: None))
    assert not container.created and not container.deleted
    assert client.entries == client.exits == 1


@pytest.mark.parametrize("mode", ["failure", "timeout", "cancellation", "sink_failure"])
def test_failed_run_cleans_up_and_does_not_report_completion(harness, mode):
    """When a create fails, an operation times out, the run is cancelled, or a record
    cannot be written, the error reaches the caller. No operations are left running,
    every test item is removed, the client is closed, and no completion record is
    written.
    """
    config = configuration(harness, operation_timeout=0.02 if mode == "timeout" else 1)
    container = Container(fail_create=mode == "failure", stall=mode in ("timeout", "cancellation"))
    client = Client(container)
    rows = []

    def emit(row):
        if mode == "sink_failure" and row["record_type"] == "phase_end":
            raise OSError("disk full")
        rows.append(row)

    async def scenario():
        task = asyncio.create_task(
            harness.run_memory_cycles(client, "db", "container", config, emit)
        )
        if mode == "cancellation":
            while not container.created:
                await asyncio.sleep(0)
            task.cancel()
        expected = {
            "failure": RuntimeError, "timeout": asyncio.TimeoutError,
            "cancellation": asyncio.CancelledError, "sink_failure": OSError,
        }[mode]
        with pytest.raises(expected):
            await task

    asyncio.run(scenario())
    assert container.active == 0
    assert list(container.rows) == ["unrelated"]
    assert client.entries == client.exits == 1
    assert not any(row["record_type"] == "completion" for row in rows)


def test_conflicting_run_cannot_clean_up_another_runs_items(harness):
    """Two runs use the same namespace and both find the container empty. The second
    run fails because the first has already created the item. Its cleanup must leave
    that item alone, so the first run can finish and delete its own item.
    """
    config = configuration(harness, pool_size=1, concurrency=1, cycles=1)
    container = Container()
    create = container.create_item
    loser_records = []
    winner_records = []

    async def scenario():
        loser_ready = asyncio.Event()
        created = asyncio.Event()
        resume_winner = asyncio.Event()

        async def race(item):
            if not loser_ready.is_set():
                loser_ready.set()
                await created.wait()
                assert item["id"] in container.rows
                raise RuntimeError("create conflict")
            result = await create(item)
            created.set()
            await resume_winner.wait()
            return result

        container.create_item = race
        loser = asyncio.create_task(
            harness.run_memory_cycles(Client(container), "db", "container", config, loser_records.append)
        )
        await loser_ready.wait()
        winner = asyncio.create_task(
            harness.run_memory_cycles(Client(container), "db", "container", config, winner_records.append)
        )
        with pytest.raises(RuntimeError, match="explicit recovery required"):
            await loser
        assert not container.deleted
        assert container.rows[config.item(0)["id"]]["memoryRun"] == winner_records[0]["run_id"]
        assert winner_records[0]["run_id"] != loser_records[0]["run_id"]
        resume_winner.set()
        await winner

    asyncio.run(asyncio.wait_for(scenario(), 5))
    assert len(container.deleted) == 1
    assert not any(row["record_type"] == "completion" for row in loser_records)


def test_cleanup_deletes_nothing_if_a_test_item_was_changed(harness):
    """If a test item no longer has the body the workload wrote, cleanup deletes
    nothing and the run fails with an error saying cleanup also failed. The item
    might not belong to this run, so it is safer to leave it for a person to check.
    """
    config = configuration(harness)
    container = Container(fail_create=True)
    client = Client(container)
    original = container.create_item

    async def corrupt(item):
        try:
            return await original(item)
        finally:
            container.rows[item["id"]]["quantity"] = 99

    container.create_item = corrupt
    with pytest.raises(RuntimeError, match="cleanup also failed"):
        asyncio.run(harness.run_memory_cycles(client, "db", "container", config, lambda _: None))
    assert not container.deleted


def test_client_close_failure_does_not_report_completion(harness):
    """If closing the client fails, the error reaches the caller and no completion
    record is written, although the test items have already been removed.
    """
    class BrokenCloseClient(Client):
        async def __aexit__(self, *_):
            self.exits += 1
            raise RuntimeError("close failed")

    client = BrokenCloseClient(Container())
    rows = []
    with pytest.raises(RuntimeError, match="close failed"):
        asyncio.run(harness.run_memory_cycles(
            client, "db", "container", configuration(harness), rows.append,
        ))
    assert list(client.container.rows) == ["unrelated"]
    assert not any(row["record_type"] == "completion" for row in rows)


@pytest.mark.parametrize("mode", ["elapsed_budget", "sampler_failure", "missing_charge"])
def test_time_limit_or_measurement_failure_stops_and_cleans_up(harness, mode, monkeypatch):
    """The run stops, removes its test items, and closes the client when the overall
    time limit is reached, when memory sampling fails, or when a successful
    operation reports no request charge. No completion record is written.
    """
    config = configuration(
        harness, max_seconds=0.15 if mode == "elapsed_budget" else 5,
    )
    container = Container(stall=mode != "missing_charge")
    client = Client(container)
    rows = []
    if mode == "missing_charge":
        original = container.create_item

        async def without_charge(item):
            return await original(item, charge=None)
        container.create_item = without_charge
    if mode == "sampler_failure":
        original_process = harness.psutil.Process
        process = original_process()

        class FailingSampler:
            pid = process.pid
            cpu_times = process.cpu_times
            num_threads = process.num_threads

            def memory_info(self):
                if container.active:
                    raise OSError("sampling failed")
                return process.memory_info()

        monkeypatch.setattr(harness.psutil, "Process", FailingSampler)
    with pytest.raises((RuntimeError, TimeoutError, OSError)):
        asyncio.run(harness.run_memory_cycles(client, "db", "container", config, rows.append))
    assert container.active == 0
    assert list(container.rows) == ["unrelated"]
    assert client.entries == client.exits == 1
    assert not any(row["record_type"] == "completion" for row in rows)


@pytest.mark.parametrize("changes", [
    {"pool_size": 0}, {"concurrency": 5}, {"partition_key": "/other"},
    {"namespace": "old"}, {"idle_seconds": float("nan")}, {"max_seconds": 0.001},
])
def test_configuration_rejects_unsafe_limits(harness, changes):
    """The configuration is rejected with `ValueError` for an empty pool, more
    concurrency than items, an unsupported partition key, a namespace that is not a
    fresh 32-character hex value, an idle time that is not a number, or a time limit
    too short to run the phases.
    """
    with pytest.raises(ValueError):
        configuration(harness, **changes)
