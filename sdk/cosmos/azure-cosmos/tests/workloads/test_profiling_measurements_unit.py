# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Offline checks of workload timing, report populations and result completeness."""

import array
import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
import gc
import importlib
import itertools
import json
import math
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import threading
from unittest.mock import Mock

import pytest

from query_items.test_query_items_contract_unit import query as driver_query

WORKLOADS = Path(__file__).resolve().parents[1] / "workloads"
STAMP = "20260919-120000000"


@pytest.fixture
def workload_path(monkeypatch):
    monkeypatch.syspath_prepend(str(WORKLOADS))


@pytest.fixture
def modules(workload_path):
    return {name: importlib.import_module(name) for name in (
        "perf_stats", "perf_results", "perf_validate", "latency_report",
        "mixed_report", "coldstart_report", "client_service_duration_report", "perf_reporter",
        "perf_reporting_config", "perf_driver_commit_gate", "workload_utils",
    )}


@pytest.mark.parametrize("concurrency", [1, 2])
@pytest.mark.parametrize("failure", [False, True])
def test_bounded_owned_maintenance_refills_and_drains(modules, monkeypatch, concurrency, failure):
    isolation = importlib.import_module("workload_isolation")
    monkeypatch.setattr(isolation.config, "WORKLOAD_MAINTENANCE_CONCURRENCY", concurrency)

    async def scenario():
        active = 0
        peak = 0
        started = []
        finished = []

        async def operation(item):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            started.append(item)
            try:
                await asyncio.sleep(0)
                if failure and item == 0:
                    raise RuntimeError("maintenance failure")
                await asyncio.sleep(0)
                finished.append(item)
            finally:
                active -= 1

        with pytest.raises(RuntimeError, match="maintenance failure") if failure else nullcontext():
            await isolation._run_maintenance(range(6), operation)
        assert active == 0
        assert peak == concurrency
        assert started == list(range(concurrency if failure else 6))
        assert finished == (list(range(1, concurrency)) if failure else list(range(6)))

    asyncio.run(scenario())


class Rows:
    def __init__(self, rows=()):
        self.rows = list(rows)

    def query_items(self, *args, **kwargs):
        return self.rows

    def upsert_item(self, row):
        self.rows.append(row)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass


def measurement(modules, **changes):
    stats = modules["perf_stats"].Stats()
    stats.record("ReadItem", 1)
    stats.record("ReadItem", 2)
    summary = stats.drain_all()[0][0]
    return {
        **summary, "workload_id": f"baseline-read-driver-{STAMP}",
        "record_type": "measurement", "process_id": "process-1",
        "interval_id": "process-1-1", "interval_number": 1,
        "interval_duration_seconds": 60.0, "elapsed_seconds": 60.0,
        "driver_commit": "a" * 40, "config_backend": "driver",
        "runtime_backend": "ItemOperationClient", "execute_calls": 2,
        "binding_build_kind": "probe", "binding_calls": 2, "attempt_calls": 2, "retry_calls": 0,
        "throttled_429": 0, "config_arrival_rate": 0,
        "config_concurrency": 1, "config_num_clients": 1,
        "config_use_sync": False, "config_proxy_enabled": False,
        **changes,
    }


def completion(row, **changes):
    return {
        "record_type": "completion", "workload_id": row["workload_id"],
        "process_id": row["process_id"], "interval_count": 1,
        "summary_count": 1, "total_count": row["count"],
        "total_errors": row["errors"], **changes,
    }


def test_interval_readers_preserve_source_and_duration(modules):
    current = measurement(modules, elapsed_seconds=660)
    source = current.copy()
    before = dict(source)
    results = modules["perf_results"]
    assert list(results.summary_rows([source])) == [current]
    assert results.interval_key(source) == current["interval_id"]
    assert results.post_warmup(source, 600)
    assert not results.post_warmup(source, 601)
    assert source == before


def test_interval_duration_must_be_positive(modules):
    row = measurement(modules, interval_duration_seconds=0)
    with pytest.raises(ValueError, match="positive"):
        list(modules["perf_results"].summary_rows([row]))


def test_interval_completion_matches_measurement(modules):
    row = measurement(modules)
    done = completion(row)
    ok, _ = modules["perf_validate"].check_completion(Rows([row, done]), "baseline-", STAMP)
    assert ok


def test_mixed_interval_summaries_share_one_duration(modules):
    read = measurement(modules, workload_id=f"mixed-blend-driver-{STAMP}")
    patch = {**read, "operation": "PatchItem"}
    _, blended, _ = modules["mixed_report"]._aggregate(Rows([read, patch]), "mixed-", STAMP)
    assert blended["driver"]["count"] == 4
    assert blended["driver"]["window_s"] == 60


@pytest.mark.parametrize("name", ["latency_report", "client_service_duration_report"])
def test_interval_report_totals(modules, name):
    row = measurement(modules)
    report = modules[name]
    current = report._aggregate(Rows([row]), "baseline-", STAMP)[0][("read", "driver")]
    assert current["count"] == 2
    assert current["errors"] == 0
    assert current["window_s"] == 60
    histogram = "hist" if name == "latency_report" else "client"
    assert current[histogram].total_count == 2


class _OfflineResultsWriter:
    def __init__(self, path, database, container):
        self.path = Path(path)

    def upsert_item(self, document):
        with self.path.open("a", encoding="utf-8") as stream:
            print(json.dumps([os.getpid(), document]), file=stream)

    def close(self):
        self.upsert_item({"record_type": "closed"})


def test_periodic_result_writes_do_not_enter_workload_counter_windows(modules, monkeypatch, tmp_path):
    module = modules["perf_reporter"]
    manager = module._ResultsManager
    monkeypatch.setattr(manager, "_registry", dict(manager._registry))
    manager.register("writer", _OfflineResultsWriter, exposed=("upsert_item", "close"))
    counts = iter([None, 42, 43])
    monkeypatch.setattr(module.backend_counters, "binding_operation_count", lambda: next(counts))
    stats = modules["perf_stats"].Stats()
    path = tmp_path / "writes.jsonl"
    reporter = module.PerfReporter(stats, {
        "report_interval": 60, "workload_id": "periodic", "commit_sha": "x", "driver_commit": "y",
        "results_endpoint": str(path), "results_database": "db", "results_container": "results",
    })
    reporter._ensure_container()
    try:
        stats.record("ReadItem", 1)
        reporter._flush()
        stats.record("ReadItem", 1)
    finally:
        reporter.stop()
    records = [json.loads(line) for line in path.read_text().splitlines()]
    assert len({pid for pid, _ in records}) == 1 and records[0][0] != os.getpid()
    assert [row["record_type"] for _, row in records] == ["measurement", "measurement", "completion", "closed"]
    assert [row["binding_calls"] for _, row in records[:2]] == [-1, 1]


def test_reporter_interval_numbers_and_execution_completion(modules):
    stats = modules["perf_stats"].Stats()
    reporter = modules["perf_reporter"].PerfReporter(
        stats, {"report_interval": 60, "workload_id": f"baseline-read-driver-{STAMP}",
                "commit_sha": "x", "driver_commit": "y"})
    reporter._container = Rows()
    stats.record("ReadItem", 1)
    stats.record_error("DeleteItemSetUpFailure", "setup failed", "")
    reporter._flush()
    reporter._flush()
    stats.record("ReadItem", 2)
    reporter.stop()
    summaries = [row for row in reporter._container.rows if row["record_type"] == "measurement"]
    assert sorted(row["interval_number"] for row in summaries) == [1, 1, 2]
    for row in summaries:
        assert row["config_backend"] == "driver"
        assert row["interval_id"] == f'{row["process_id"]}-{row["interval_number"]}'
        assert row["interval_duration_seconds"] > 0
        assert "measurement_version" not in row
        assert not any(field.startswith("window_") for field in row)
    completed = [row for row in reporter._container.rows if row["record_type"] == "completion"]
    assert len(completed) == 1
    done = completed[0]
    assert done["interval_count"] == 2 and done["summary_count"] == 3
    assert done["total_count"] == 2 and done["total_errors"] == 1
    assert "measurement_version" not in done and "operation" not in done
    assert not any(field.startswith("window_") for field in done)
    ok, _ = modules["perf_validate"].check_completion(reporter._container, "baseline-", STAMP)
    assert ok


def test_deferred_reporter_freezes_measurement_before_publication(modules, monkeypatch):
    module = modules["perf_reporter"]
    stats = modules["perf_stats"].Stats()
    clock, calls, cpu = [0.0], [0], [0.0]
    monkeypatch.setattr(module.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(module, "_get_cpu_times", lambda process: (cpu[0], 0.0))
    for name in ("execute_count", "page_fetch_count", "binding_operation_count", "binding_attempt_count"):
        monkeypatch.setattr(module.backend_counters, name, lambda: calls[0])
    reporter = module.PerfReporter(stats, {
        "report_interval": 15, "workload_id": f"baseline-read-driver-{STAMP}",
        "commit_sha": "x", "driver_commit": "y",
        "report_after_load": True, "measurement_seconds": 60,
    })
    reporter.start()
    assert reporter._thread is None and reporter._client is None
    clock[0], calls[0], cpu[0] = 10.0, 3, 1.0
    reporter.begin_measurement([120.0, 12.0, 3.0])
    stats.record("ReadItem", 2)
    stats.record("ReadItem", 3)
    clock[0], calls[0], cpu[0] = 70.0, 5, 1.25
    reporter.finish_measurement()
    clock[0], calls[0], cpu[0] = 1000.0, 500, 9.0
    rows = Rows()

    def connect():
        reporter._container = rows
        clock[0] += 30
        cpu[0] += 2
    monkeypatch.setattr(reporter, "_ensure_container", connect)
    reporter.stop()
    row, done = rows.rows
    assert row["count"] == done["total_count"] == 2
    assert row["interval_duration_seconds"] == row["elapsed_seconds"] == 60
    assert row["cpu_seconds"] == 0.25
    assert row["execute_calls"] == row["binding_calls"] == row["attempt_calls"] == 2
    assert row["page_fetches"] == 2
    assert row["max_ms"] == 3 and row["warmup_read_ms"] == [120.0, 12.0, 3.0]
    assert row["cold_first_ms"] == 120 and row["measured_first_n_ms"] == [2, 3]
    assert row["latency_population"] == "post_warmup"
    assert done["record_type"] == "completion" and done["interval_count"] == 1
    assert modules["perf_validate"].check_completion(rows, "baseline-", STAMP)[0]


def test_deferred_reporter_does_not_publish_incomplete_run(modules, monkeypatch):
    reporter = modules["perf_reporter"].PerfReporter(modules["perf_stats"].Stats(), {
        "report_after_load": True,
    })
    monkeypatch.setattr(reporter, "_ensure_container",
                        lambda: pytest.fail("Incomplete run reached results storage"))
    reporter.start()
    with pytest.raises(RuntimeError, match="Incomplete read measurement"):
        reporter.stop()


def test_bounded_read_start_reporter_defers_thread_and_results_client(modules, monkeypatch):
    workload = importlib.import_module("workload")
    monkeypatch.setattr(workload, "WORKLOAD_READ_MEASUREMENT_SECONDS", 60)
    monkeypatch.setenv("PERF_ENABLED", "true")
    monkeypatch.setattr(workload, "get_perf_config", lambda: {
        "enabled": True, "results_endpoint": "https://unused.invalid",
    })
    stats, reporter = workload._start_reporter()
    assert reporter._stats is stats
    assert reporter._after_load and reporter._config["measurement_seconds"] == 60
    assert reporter._thread is None and reporter._client is None
    monkeypatch.setenv("PERF_ENABLED", "false")
    with pytest.raises(ValueError, match="require PERF_ENABLED"):
        workload._start_reporter()


@pytest.mark.parametrize("operation", ["read", "create", "upsert", "replace", "delete", "patch"])
def test_bounded_point_start_reporter_defers_thread_and_results_client(modules, monkeypatch, operation):
    workload = importlib.import_module("workload")
    monkeypatch.setattr(workload, "WORKLOAD_MEASUREMENT_SECONDS", 60)
    monkeypatch.setattr(workload, "WORKLOAD_READ_MEASUREMENT_SECONDS", 0)
    monkeypatch.setattr(workload, "WORKLOAD_OPERATIONS", {operation})
    monkeypatch.setattr(workload, "CONCURRENT_REQUESTS", 4 if operation == "delete" else 1)
    monkeypatch.setenv("WORKLOAD_ITEM_NAMESPACE", "a" * 32)
    monkeypatch.setenv("PERF_ENABLED", "true")
    monkeypatch.setattr(workload, "get_perf_config", lambda: {
        "enabled": True, "results_endpoint": "https://unused.invalid",
    })
    stats, reporter = workload._start_reporter()
    assert reporter._stats is stats and reporter._after_load
    assert reporter._config["measurement_operation"] == operation
    assert reporter._config["measurement_seconds"] == 60
    assert reporter._thread is None and reporter._client is None
    metadata = reporter._measurement_metadata()
    assert metadata["measurement_concurrency"] == (4 if operation == "delete" else 1)
    assert metadata["measurement_scheduling"] == ("continuous_refill" if operation == "delete" else "serial")
    assert metadata["measurement_includes_inflight_drain"]


@pytest.mark.parametrize("failure", [None, "warmup", "interrupt", "cleanup"])
def test_bounded_read_lifecycle_keeps_same_client_and_reports_after_load(modules, monkeypatch, failure):

    workload = importlib.import_module("workload")
    events, stop, deadline = [], [], []
    stats = modules["perf_stats"].Stats()
    reporter = modules["perf_reporter"].PerfReporter(stats, {
        "report_interval": 15, "workload_id": f"baseline-read-driver-{STAMP}",
        "commit_sha": "x", "driver_commit": "y",
        "report_after_load": True, "measurement_seconds": 60,
    })
    rows = Rows()
    reporter.start()

    def connect():
        assert events[-1] == "exit"
        reporter._container = rows
        events.append("report")
    monkeypatch.setattr(reporter, "_ensure_container", connect)

    class Client:
        def __init__(self, *args, **kwargs):
            events.append("construct")
            self.reads = 0

        async def __aenter__(self):
            events.append("enter")
            return self

        async def __aexit__(self, *args):
            events.append("exit")
            if failure == "cleanup":
                raise RuntimeError("cleanup failed")

        def get_database_client(self, name):
            return self

        def get_container_client(self, name):
            return self

        async def read_item(self, *args, **kwargs):
            self.reads += 1
            events.append("read")
            assert reporter._client is None and reporter._thread is None and not rows.rows
            if failure == "warmup":
                raise RuntimeError("warmup failed")
            if self.reads <= 3:
                assert not deadline
            else:
                assert self.reads == 4 and len(reporter._warmup_ms) == 3
                if failure == "interrupt":
                    stop[0].set()
                # Completion of the in-flight call must still be awaited.
                deadline[0]()
            return {}

    for name, value in {
        "AsyncClient": Client, "WORKLOAD_READ_MEASUREMENT_SECONDS": 60,
        "WORKLOAD_MANAGE_CLIENT_LIFECYCLE": True,
        "WORKLOAD_LOOP_LAG_MONITOR": False, "_start_reporter": lambda: (stats, reporter),
        "_install_async_stop": lambda event: stop.append(event),
        "_wrap_backend_for_counting": lambda *args, **kwargs: None,
        "_maybe_freeze_gc": lambda logger: None,
    }.items():
        monkeypatch.setattr(workload, name, value)
    original_sleep = asyncio.sleep

    async def skip_setup_sleep(delay):
        assert delay == 1
        await original_sleep(0)
    monkeypatch.setattr(workload.asyncio, "sleep", skip_setup_sleep)

    async def run():
        loop = asyncio.get_running_loop()
        def schedule(seconds, callback):
            assert seconds == 60 and events.count("read") == 3
            deadline.append(callback)
            return Mock()
        monkeypatch.setattr(loop, "call_later", schedule)
        await workload.run_workload_async("test", Mock())
    if failure:
        with pytest.raises(RuntimeError, match="warm-up failed|interrupted|cleanup failed"):
            asyncio.run(run())
        assert not rows.rows and "report" not in events
    else:
        asyncio.run(run())
        assert events == ["construct", "enter", "read", "read", "read", "read", "exit", "report"]
        row, done = rows.rows
        assert row["count"] == done["total_count"] == 1
        assert row["warmup_read_count"] == 3 and len(row["cold_first_n_ms"]) == 3


@pytest.mark.parametrize("setting", ["WORKLOAD_USE_PROXY", "COSMOS_USE_MULTIPLE_WRITABLE_LOCATIONS"])
def test_unsupported_workload_transport_options_fail_before_client_setup(modules, monkeypatch, setting):
    monkeypatch.setenv(setting, "true")
    with pytest.raises(ValueError, match=setting):
        runpy.run_path(str(WORKLOADS / "workload_configs.py"))


@pytest.mark.parametrize("changes", [
    {"WORKLOAD_READ_MEASUREMENT_SECONDS": "-1"},
    {"WORKLOAD_READ_MEASUREMENT_SECONDS": "nan"},
    {"WORKLOAD_OPERATIONS": "read,create"},
    {"COSMOS_CONCURRENT_REQUESTS": "2"},
    {"WORKLOAD_NUM_CLIENTS": "2"},
    {"WORKLOAD_ARRIVAL_RATE": "1"},
    {"WORKLOAD_USE_SYNC": "true"},
    {"WORKLOAD_USE_PROXY": "true"},
    {"WORKLOAD_MANAGE_CLIENT_LIFECYCLE": "false"},
])
def test_bounded_read_configuration_rejects_unsupported_modes(modules, monkeypatch, changes):
    for name, value in {
        "WORKLOAD_READ_MEASUREMENT_SECONDS": "60", "WORKLOAD_OPERATIONS": "read",
        "COSMOS_CONCURRENT_REQUESTS": "1", "WORKLOAD_NUM_CLIENTS": "1",
        "WORKLOAD_ARRIVAL_RATE": "0", "WORKLOAD_USE_SYNC": "false",
        "WORKLOAD_USE_PROXY": "false", "WORKLOAD_MANAGE_CLIENT_LIFECYCLE": "true",
        "WORKLOAD_MIX": "", **changes,
    }.items():
        monkeypatch.setenv(name, value)
    with pytest.raises(ValueError):
        runpy.run_path(str(WORKLOADS / "workload_configs.py"))


@pytest.mark.parametrize("operation,failure,new_upsert", [
    ("read", None, False), ("create", None, False), ("upsert", None, False),
    ("upsert", None, True), ("replace", None, False), ("delete", None, False),
    ("patch", None, False), ("create", "warmup", False),
    ("create", "interrupt", False), ("create", "cleanup", False),
    ("create", "inventory", False), ("create", "foreign", False),
    ("replace", "prepare", False), ("delete", "pool", False),
    ("create", "existing_namespace", False), ("create", "manifest", False),
])
def test_bounded_point_lifecycle_isolates_service_work(
    modules, monkeypatch, tmp_path, operation, failure, new_upsert,
):
    from azure.core import MatchConditions

    workload = importlib.import_module("workload")
    isolation = importlib.import_module("workload_isolation")
    restoration = importlib.import_module("profiling_restore_orders")
    config, utils = isolation.config, isolation.utils
    namespace = "a" * 32
    manifest_path = tmp_path / "ownership.json"
    environment = {
        "COSMOS_URI": "https://unused.invalid:443/", "COSMOS_DATABASE": "orders-db",
        "COSMOS_CONTAINER": "orders", "COSMOS_PARTITION_KEY": "id", "COSMOS_MAX_ITEM_INDEX": "1",
        "RESULTS_COSMOS_URI": "https://unused.invalid:443/", "RESULTS_COSMOS_DATABASE": "results-db",
        "RESULTS_COSMOS_CONTAINER": "results", "WORKLOAD_DOC_PROFILE": "orders",
        "WORKLOAD_ITEM_NAMESPACE": namespace, "WORKLOAD_MEASUREMENT_MANIFEST": str(manifest_path),
    }
    for key, value in environment.items():
        monkeypatch.setenv(key, value)
    selected = restoration.restoration_config(os.environ, (
        environment["COSMOS_URI"], environment["COSMOS_DATABASE"], environment["COSMOS_CONTAINER"],
    ))
    manifest_path.write_text(json.dumps({
        **selected, "namespace": "b" * 32 if failure == "manifest" else namespace,
    }), encoding="utf-8")
    for key, value in {
        "COSMOS_URI": environment["COSMOS_URI"], "COSMOS_DATABASE": "orders-db",
        "COSMOS_CONTAINER": "orders", "COSMOS_CREDENTIAL": "unused",
        "WORKLOAD_ITEM_NAMESPACE": namespace, "WORKLOAD_MEASUREMENT_MANIFEST": str(manifest_path),
        "MAX_ITEM_INDEX": 1, "WORKLOAD_DELETE_ITEM_COUNT": 4 if failure == "pool" else 5,
    }.items():
        monkeypatch.setattr(config, key, value)
    for key, value in {"WORKLOAD_DOC_PROFILE": "orders", "WORKLOAD_ITEM_NAMESPACE": namespace,
                       "PARTITION_KEY": "id", "MAX_ITEM_INDEX": 1}.items():
        monkeypatch.setattr(utils, key, value)
    monkeypatch.setattr(utils.random, "random", lambda: 0.0 if new_upsert else 0.5)
    stats = modules["perf_stats"].Stats()
    reporter = modules["perf_reporter"].PerfReporter(stats, {
        "report_interval": 15, "workload_id": f"baseline-{operation}-driver-{STAMP}",
        "commit_sha": "x", "driver_commit": "y", "report_after_load": True,
        "measurement_seconds": 60, "measurement_operation": operation,
    })
    rows, events, stop, deadline, calls = Rows(), [], [], [], [0]
    original = {f"order-{index}": utils.create_seed_item(index) for index in range(2)}
    stored = {key: {**value, "_etag": "original"} for key, value in original.items()}
    if failure == "existing_namespace":
        item = utils.create_random_item()
        stored[item["id"]] = {**item, "_etag": "already-owned"}
    main_calls = []
    for name in ("execute_count", "binding_operation_count", "binding_attempt_count"):
        monkeypatch.setattr(modules["perf_reporter"].backend_counters, name, lambda: calls[0])

    def connect():
        assert events[-1] == "main-exit"
        reporter._container = rows
        events.append("report")
    monkeypatch.setattr(reporter, "_ensure_container", connect)

    class Client:
        def __init__(self, *args, maintenance=False, **kwargs):
            self.maintenance = maintenance
            self.kind = "maintenance" if self.maintenance else "main"

        async def __aenter__(self):
            events.append(self.kind + "-enter")
            return self

        async def __aexit__(self, *args):
            events.append(self.kind + "-exit")

        def get_database_client(self, name):
            return self

        def get_container_client(self, name):
            return self

        async def read(self, **kwargs):
            return {"partitionKey": {"paths": ["/id"]}}

        def query_items(self, query, **kwargs):
            assert self.maintenance
            assert not deadline or reporter._measurement_end is not None or failure
            prefix = kwargs["parameters"][0]["value"]
            values = [dict(item) for key, item in stored.items() if key.startswith(prefix)]
            if main_calls and failure == "inventory":
                values = []
            if main_calls and failure == "foreign":
                values.append(dict(stored["order-0"]))
            async def iterate():
                for item in values:
                    yield item
            return iterate()

        async def perform(self, name, *args, **kwargs):
            calls[0] += 1
            if self.maintenance and name == "create" and args[0]["id"] == f"workload-claim-{namespace}":
                assert args[0]["id"] not in stored
                stored[args[0]["id"]] = {**args[0], "_etag": "claim"}
                return stored[args[0]["id"]]
            if self.maintenance and name == "delete" and args[0] == f"workload-claim-{namespace}":
                assert kwargs["etag"] == "claim" and kwargs["match_condition"] == MatchConditions.IfNotModified
                del stored[args[0]]
                return
            if not self.maintenance:
                main_calls.append((self, name))
                assert name == operation
                assert reporter._client is None and reporter._thread is None and not rows.rows
                if failure == "warmup":
                    raise RuntimeError("warmup failed")
                if len(main_calls) <= 3:
                    assert not deadline
                elif failure != "pool":
                    assert len(main_calls) == 4 and len(reporter._warmup_ms) == 3
                    if failure == "interrupt":
                        stop[0].set()
                    deadline[0]()
            elif name == "delete":
                assert reporter._measurement_end is not None or failure
                assert args[0].startswith(f"order-{namespace}-")
                assert kwargs["etag"] == stored[args[0]]["_etag"]
                assert kwargs["match_condition"] == MatchConditions.IfNotModified
                if failure == "cleanup":
                    raise RuntimeError("cleanup failed")
            elif name == "create":
                assert not deadline and not main_calls
            else:
                pytest.fail("Unexpected maintenance operation")
            if name in ("create", "upsert", "replace"):
                item = args[1] if name == "replace" else args[0]
                if name == "create":
                    assert item["id"] not in stored
                stored[item["id"]] = {**item, "_etag": "owned"}
                if self.maintenance and failure == "prepare":
                    raise RuntimeError("preparation response lost after commit")
            elif name == "delete":
                del stored[args[0]]
            elif name == "patch":
                stored[args[0]]["quantity"] = args[2][0]["value"]
            assert "response_hook" not in kwargs
            # Successful writes/deletes may return no content; ownership still advances.
            return None

    def sdk_method(name):
        async def invoke(self, *args, **kwargs):
            return await self.perform(name, *args, **kwargs)
        return invoke
    for name in ("read", "create", "upsert", "replace", "delete", "patch"):
        setattr(Client, name + "_item", sdk_method(name))
    for name, value in {
        "AsyncClient": Client, "WORKLOAD_MEASUREMENT_SECONDS": 60,
        "CONCURRENT_REQUESTS": 1,
        "WORKLOAD_READ_MEASUREMENT_SECONDS": 0, "WORKLOAD_OPERATIONS": {operation},
        "WORKLOAD_MANAGE_CLIENT_LIFECYCLE": True,
        "WORKLOAD_LOOP_LAG_MONITOR": False, "_start_reporter": lambda: (stats, reporter),
        "_install_async_stop": lambda event: stop.append(event),
        "_wrap_backend_for_counting": lambda *args, **kwargs: None,
        "_maybe_freeze_gc": lambda logger: None,
    }.items():
        monkeypatch.setattr(workload, name, value)
    monkeypatch.setattr(isolation, "CosmosClient", lambda *a, **kw: Client(*a, maintenance=True, **kw))
    original_sleep = asyncio.sleep
    async def skip_setup_sleep(delay):
        await original_sleep(0)
    monkeypatch.setattr(workload.asyncio, "sleep", skip_setup_sleep)

    async def run():
        loop = asyncio.get_running_loop()
        def schedule(seconds, callback):
            assert seconds == 60 and len(main_calls) == 3
            assert not any(event == "report" for event in events)
            assert events.count("maintenance-enter") == events.count("maintenance-exit")
            deadline.append(callback)
            return Mock()
        monkeypatch.setattr(loop, "call_later", schedule)
        await workload.run_workload_async("test", Mock())
    if failure:
        reason = {
            "warmup": "warm-up failed", "interrupt": "interrupted", "cleanup": "cleanup failed",
            "inventory": "inventory did not cover", "foreign": "Unexpected item",
            "prepare": "preparation response lost", "pool": "delete pool exhausted",
            "existing_namespace": "namespace is not empty", "manifest": "namespace differs",
        }[failure]
        with pytest.raises((RuntimeError, ValueError), match=reason):
            asyncio.run(run())
        assert not rows.rows
    else:
        asyncio.run(run())
        row, done = rows.rows
        assert row["count"] == done["total_count"] == 1
        assert row["binding_calls"] == row["execute_calls"] == row["attempt_calls"] == 1
        assert row["warmup_operation"] == operation and row["warmup_count"] == 3
        assert len(row["warmup_ms"]) == 3 and row["operation"] == isolation.OPERATIONS[operation]
        assert ("warmup_read_count" in row) == (operation == "read")
        if operation != "read":
            assert row["measurement_item_namespace"] == namespace
        assert len({id(client) for client, _ in main_calls}) == 1
    for key, value in original.items():
        assert {field: data for field, data in stored[key].items() if field != "_etag"} == value
    if failure not in ("cleanup", "inventory", "foreign", "existing_namespace"):
        assert set(stored) == set(original)
    if failure == "foreign":
        assert len(stored) == len(original) + 4
    if failure == "existing_namespace":
        assert not main_calls and len(stored) == len(original) + 1


@pytest.mark.parametrize("changes", [
    {"WORKLOAD_MEASUREMENT_SECONDS": "-1"}, {"WORKLOAD_MEASUREMENT_SECONDS": "nan"},
    {"WORKLOAD_READ_MEASUREMENT_SECONDS": "60", "WORKLOAD_OPERATIONS": "read"},
    {"WORKLOAD_OPERATIONS": "read,create"}, {"WORKLOAD_OPERATIONS": "query"},
    {"WORKLOAD_ARRIVAL_RATE": "1", "COSMOS_CONCURRENT_REQUESTS": "2"}, {"WORKLOAD_NUM_CLIENTS": "2"},
    {"WORKLOAD_USE_SYNC": "true"}, {"WORKLOAD_USE_PROXY": "true"},
    {"WORKLOAD_MANAGE_CLIENT_LIFECYCLE": "false"}, {"COSMOS_CONCURRENT_REQUESTS": "0"},
    {"WORKLOAD_MIX": "create=1"}, {"WORKLOAD_ITEM_NAMESPACE": ""},
    {"WORKLOAD_MEASUREMENT_MANIFEST": ""}, {"WORKLOAD_DOC_PROFILE": "default"},
    {"WORKLOAD_OPERATIONS": "delete", "WORKLOAD_DELETE_ITEM_COUNT": "3"},
])
def test_bounded_point_configuration_rejects_unsafe_modes(modules, monkeypatch, changes):
    for name, value in {
        "WORKLOAD_MEASUREMENT_SECONDS": "60", "WORKLOAD_READ_MEASUREMENT_SECONDS": "0",
        "WORKLOAD_OPERATIONS": "create", "COSMOS_CONCURRENT_REQUESTS": "1", "WORKLOAD_NUM_CLIENTS": "1",
        "WORKLOAD_ARRIVAL_RATE": "0", "WORKLOAD_USE_SYNC": "false", "WORKLOAD_USE_PROXY": "false",
        "WORKLOAD_MANAGE_CLIENT_LIFECYCLE": "true", "WORKLOAD_MIX": "",
        "WORKLOAD_DOC_PROFILE": "orders", "WORKLOAD_ITEM_NAMESPACE": "a" * 32,
        "WORKLOAD_MEASUREMENT_MANIFEST": "ownership.json", **changes,
    }.items():
        monkeypatch.setenv(name, value)
    with pytest.raises(ValueError):
        runpy.run_path(str(WORKLOADS / "workload_configs.py"))


@pytest.mark.parametrize("operations,valid", [
    ("create", True), ("upsert", True), ("patch", True), ("read", False), ("read,create", False),
])
def test_maintenance_concurrency_only_for_one_bounded_write(modules, monkeypatch, operations, valid):
    for name, value in {
        "WORKLOAD_MEASUREMENT_SECONDS": "60", "WORKLOAD_READ_MEASUREMENT_SECONDS": "0",
        "WORKLOAD_OPERATIONS": operations, "COSMOS_CONCURRENT_REQUESTS": "1", "WORKLOAD_NUM_CLIENTS": "1",
        "WORKLOAD_ARRIVAL_RATE": "0", "WORKLOAD_USE_SYNC": "false", "WORKLOAD_USE_PROXY": "false",
        "WORKLOAD_MANAGE_CLIENT_LIFECYCLE": "true", "WORKLOAD_MIX": "",
        "WORKLOAD_DOC_PROFILE": "orders" if operations != "read" else "default",
        "WORKLOAD_ITEM_NAMESPACE": "a" * 32 if operations != "read" else "",
        "WORKLOAD_MEASUREMENT_MANIFEST": "ownership.json" if operations != "read" else "",
        "COSMOS_PARTITION_KEY": "id", "WORKLOAD_MAINTENANCE_CONCURRENCY": "8",
    }.items():
        monkeypatch.setenv(name, value)
    if valid:
        assert runpy.run_path(str(WORKLOADS / "workload_configs.py"))["WORKLOAD_MAINTENANCE_CONCURRENCY"] == 8
    else:
        with pytest.raises(ValueError, match="one bounded write operation"):
            runpy.run_path(str(WORKLOADS / "workload_configs.py"))


@pytest.mark.parametrize("concurrency,pool,valid", [
    ("1", "4", True), ("4", "7", True), ("4", "6", False),
    ("0", "7", False), (None, "30000", False),
])
def test_bounded_delete_concurrency_requires_explicit_capacity(
    modules, monkeypatch, concurrency, pool, valid,
):
    for name, value in {
        "WORKLOAD_MEASUREMENT_SECONDS": "15", "WORKLOAD_READ_MEASUREMENT_SECONDS": "0",
        "WORKLOAD_OPERATIONS": "delete", "WORKLOAD_NUM_CLIENTS": "1",
        "WORKLOAD_ARRIVAL_RATE": "0", "WORKLOAD_USE_SYNC": "false", "WORKLOAD_USE_PROXY": "false",
        "WORKLOAD_MANAGE_CLIENT_LIFECYCLE": "true", "WORKLOAD_MIX": "",
        "WORKLOAD_DOC_PROFILE": "orders", "WORKLOAD_ITEM_NAMESPACE": "a" * 32,
        "WORKLOAD_MEASUREMENT_MANIFEST": "ownership.json", "WORKLOAD_DELETE_ITEM_COUNT": pool,
        "COSMOS_PARTITION_KEY": "id",
    }.items():
        monkeypatch.setenv(name, value)
    if concurrency is None:
        monkeypatch.delenv("COSMOS_CONCURRENT_REQUESTS", raising=False)
    else:
        monkeypatch.setenv("COSMOS_CONCURRENT_REQUESTS", concurrency)
    if valid:
        config = runpy.run_path(str(WORKLOADS / "workload_configs.py"))
        assert config["CONCURRENT_REQUESTS"] == int(concurrency)
    else:
        with pytest.raises(ValueError):
            runpy.run_path(str(WORKLOADS / "workload_configs.py"))


@pytest.mark.parametrize("ending", ["deadline", "interrupt", "pool", "failed_call", "cancel"])
def test_bounded_delete_refills_and_drains_before_freeze(modules, monkeypatch, ending):

    workload = importlib.import_module("workload")
    isolation = importlib.import_module("workload_isolation")
    stats = modules["perf_stats"].Stats()
    reporter = Mock()
    issued, finished, timers = [], [], []
    active, peak = [0], [0]
    monkeypatch.setattr(workload, "WORKLOAD_MEASUREMENT_SECONDS", 15)
    monkeypatch.setattr(workload, "WORKLOAD_READ_MEASUREMENT_SECONDS", 0)
    monkeypatch.setattr(workload, "CONCURRENT_REQUESTS", 2)
    monkeypatch.setattr(workload, "WORKLOAD_LOOP_LAG_MONITOR", False)
    monkeypatch.setattr(workload, "_maybe_freeze_gc", lambda logger: None)

    async def run():
        stop, release, refill, both_started = (asyncio.Event() for _ in range(4))
        loop = asyncio.get_running_loop()
        monkeypatch.setattr(loop, "call_later", lambda seconds, callback: timers.append(callback) or Mock())
        owner = None

        class Container:
            async def delete_item(self, item, partition_key, **kwargs):
                assert partition_key == item and item not in issued
                issued.append(item)
                if len(issued) <= 3:
                    assert not timers
                    return
                active[0] += 1
                peak[0] = max(peak[0], active[0])
                try:
                    if item == "4":
                        both_started.set()
                        await release.wait()
                    elif item == "3":
                        await both_started.wait()
                        if ending == "pool":
                            refill.set()
                    else:
                        # Slot 3 refills while slot 4 is still waiting: not a wave.
                        assert item == "5" and "4" not in finished
                        refill.set()
                        if ending == "deadline":
                            timers[0]()
                        elif ending == "interrupt":
                            stop.set()
                        elif ending == "cancel":
                            owner.cancel()
                            await asyncio.sleep(0)
                        else:
                            raise RuntimeError("service failed")
                finally:
                    active[0] -= 1
                    finished.append(item)

        point = isolation.PointMeasurement(Container(), "delete")
        point.items = [str(i) for i in range(5 if ending == "pool" else 20)]
        point.expected_items = len(point.items)

        def freeze():
            assert active[0] == 0 and "4" in finished
        reporter.finish_measurement.side_effect = freeze
        owner = asyncio.create_task(workload._run_bounded_operations(point, stats, reporter, stop, Mock()))
        await refill.wait()
        await asyncio.sleep(0)
        assert not reporter.finish_measurement.called
        if ending != "cancel":
            assert not owner.done()
        release.set()
        if ending == "deadline":
            await owner
            reporter.finish_measurement.assert_called_once()
            assert point.expected_items == 14
        else:
            error = asyncio.CancelledError if ending == "cancel" else RuntimeError
            with pytest.raises(error):
                await owner
            reporter.finish_measurement.assert_not_called()
        assert active[0] == 0 and peak[0] == 2
        assert len(issued) == (5 if ending == "pool" else 6)
        assert point.delete_index == len(issued)

    asyncio.run(run())


def _bounded_run_settings(monkeypatch, workload, concurrency, rate):
    for name, value in {
        "WORKLOAD_MEASUREMENT_SECONDS": 15, "WORKLOAD_READ_MEASUREMENT_SECONDS": 0,
        "CONCURRENT_REQUESTS": concurrency, "WORKLOAD_ARRIVAL_RATE": rate, "WORKLOAD_MAX_INFLIGHT": 4,
        "WORKLOAD_LOOP_LAG_MONITOR": False, "_maybe_freeze_gc": lambda logger: None,
    }.items():
        monkeypatch.setattr(workload, name, value)


def _capture_measurement_timer(monkeypatch, loop, timers):
    original = loop.call_later

    def call_later(seconds, callback, *args):
        if seconds == 15:
            timers.append(callback)
            return Mock()
        return original(seconds, callback, *args)
    monkeypatch.setattr(loop, "call_later", call_later)


@pytest.mark.parametrize("operation,ending", [("create", "deadline"), ("delete", "deadline"), ("delete", "pool")])
def test_bounded_fixed_rate_paces_owned_writes(modules, monkeypatch, operation, ending):
    workload = importlib.import_module("workload")
    isolation = importlib.import_module("workload_isolation")
    stats = modules["perf_stats"].Stats()
    reporter = Mock()
    timers, calls = [], []
    _bounded_run_settings(monkeypatch, workload, 1, 1000.0)
    # A fake clock that moves 1 ms (one 1000/s slot) per read keeps the schedule always
    # due, so launches depend on the in-flight limit only, not on how fast this machine runs.
    clock = itertools.count(0, 1_000_000)
    monkeypatch.setattr(modules["workload_utils"].time, "perf_counter_ns", lambda: next(clock))

    async def run():
        _capture_measurement_timer(monkeypatch, asyncio.get_running_loop(), timers)

        class Container:
            async def _call(self, item_id):
                calls.append(item_id)
                position = len(calls)  # other calls can start during the await below
                await asyncio.sleep(0)
                if position == 8 and ending == "deadline":
                    timers[0]()

            async def create_item(self, body, **kwargs):
                await self._call(body["id"])
                return body

            async def delete_item(self, item, partition_key, **kwargs):
                assert partition_key == item
                await self._call(item)

        point = isolation.PointMeasurement(Container(), operation)
        ids = iter(range(1000))
        monkeypatch.setattr(point, "_new_item", lambda: {"id": f"order--{next(ids)}"})
        if operation == "delete":
            point.items = [str(i) for i in range(6 if ending == "pool" else 100)]
            point.expected_items = len(point.items)
        start = point.expected_items
        measured = workload._run_bounded_operations(point, stats, reporter, asyncio.Event(), Mock())
        if ending == "pool":
            with pytest.raises(RuntimeError, match="delete pool exhausted"):
                await measured
            reporter.finish_measurement.assert_not_called()
            assert calls == point.items and point.expected_items == 0
            return
        await measured
        reporter.finish_measurement.assert_called_once()
        schedule, = stats.schedule_snapshot()
        launched = schedule["launched_count"]
        assert launched >= 5 and len(calls) == 3 + launched
        assert stats._timings[(point.label, "success")]["delay_before_call"]["hist"].total_count == launched
        step = 1 if operation == "create" else -1
        assert point.expected_items == start + step * (3 + launched)

    asyncio.run(run())


def test_bounded_slots_refill_for_non_delete_operations(modules, monkeypatch):
    workload = importlib.import_module("workload")
    isolation = importlib.import_module("workload_isolation")
    stats = modules["perf_stats"].Stats()
    reporter = Mock()
    timers, active, peak = [], [0], [0]
    _bounded_run_settings(monkeypatch, workload, 3, 0.0)

    async def run():
        _capture_measurement_timer(monkeypatch, asyncio.get_running_loop(), timers)
        created = []

        class Container:
            async def create_item(self, body, **kwargs):
                created.append(body["id"])
                active[0] += 1
                peak[0] = max(peak[0], active[0])
                await asyncio.sleep(0)
                active[0] -= 1
                if len(created) == 20:
                    timers[0]()
                return body

        point = isolation.PointMeasurement(Container(), "create")
        ids = iter(range(1000))
        monkeypatch.setattr(point, "_new_item", lambda: {"id": f"order--{next(ids)}"})
        await workload._run_bounded_operations(point, stats, reporter, asyncio.Event(), Mock())
        reporter.finish_measurement.assert_called_once()
        assert peak[0] == 3 and active[0] == 0 and point.expected_items == len(created)
        assert not stats.schedule_snapshot()

    asyncio.run(run())


@pytest.mark.parametrize("changes,valid", [
    ({"WORKLOAD_OP_TIMING_FILE": "times.bin"}, True),
    ({"WORKLOAD_OP_TIMING_FILE": "times.bin", "WORKLOAD_OPERATIONS": "read"}, False),
    ({"WORKLOAD_OP_TIMING_FILE": "times.bin", "WORKLOAD_ARRIVAL_RATE": "100"}, False),
    ({"WORKLOAD_OP_TIMING_FILE": "times.bin", "WORKLOAD_MEASUREMENT_SECONDS": "0"}, False),
    ({"WORKLOAD_OP_DETAIL": "true"}, False),
    ({"COSMOS_CONCURRENT_REQUESTS": "32"}, True),
    ({"WORKLOAD_ARRIVAL_RATE": "100"}, True),
    ({"WORKLOAD_OPERATIONS": "delete", "WORKLOAD_ARRIVAL_RATE": "4", "WORKLOAD_DELETE_ITEM_COUNT": "64"}, True),
    ({"WORKLOAD_OPERATIONS": "delete", "WORKLOAD_ARRIVAL_RATE": "4", "WORKLOAD_DELETE_ITEM_COUNT": "63"}, False),
    ({"WORKLOAD_ARRIVAL_RATE": "100", "COSMOS_CONCURRENT_REQUESTS": "2"}, False),
    ({"COSMOS_CONCURRENT_REQUESTS": None}, False),
])
def test_bounded_point_traffic_modes(modules, monkeypatch, changes, valid):
    for name, value in {
        "WORKLOAD_MEASUREMENT_SECONDS": "15", "WORKLOAD_READ_MEASUREMENT_SECONDS": "0",
        "WORKLOAD_OPERATIONS": "create", "COSMOS_CONCURRENT_REQUESTS": "1", "WORKLOAD_NUM_CLIENTS": "1",
        "WORKLOAD_ARRIVAL_RATE": "0", "WORKLOAD_USE_SYNC": "false", "WORKLOAD_USE_PROXY": "false",
        "WORKLOAD_MANAGE_CLIENT_LIFECYCLE": "true", "WORKLOAD_MIX": "", "COSMOS_PARTITION_KEY": "id",
        "WORKLOAD_DOC_PROFILE": "orders", "WORKLOAD_ITEM_NAMESPACE": "a" * 32,
        "WORKLOAD_MEASUREMENT_MANIFEST": "ownership.json", "WORKLOAD_DELETE_ITEM_COUNT": "0", **changes,
    }.items():
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)
    if valid:
        runpy.run_path(str(WORKLOADS / "workload_configs.py"))
    else:
        with pytest.raises(ValueError):
            runpy.run_path(str(WORKLOADS / "workload_configs.py"))


@pytest.mark.parametrize("inventory", ["query", "external"])
def test_shared_manifest_excludes_other_writers_and_sweeps(modules, monkeypatch, inventory):
    from azure.core import MatchConditions
    from azure.cosmos.exceptions import CosmosResourceExistsError
    isolation = importlib.import_module("workload_isolation")
    helper = importlib.import_module("profiling_owned_items")
    namespace = "a" * 32
    monkeypatch.setattr(isolation.config, "WORKLOAD_OWNED_INVENTORY", inventory)
    monkeypatch.setattr(isolation.config, "WORKLOAD_ITEM_NAMESPACE", namespace)
    monkeypatch.setattr(isolation, "restoration_config", lambda environ, confirmed: {})
    monkeypatch.setattr(isolation, "load_manifest", lambda path, selected: {"namespace": namespace})

    class Container:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            pass

        async def read(self, **kwargs):
            return {"partitionKey": {"paths": ["/id"]}}

        async def create_item(self, item, **kwargs):
            if item["id"] in stored:
                raise CosmosResourceExistsError(message="claimed")
            stored[item["id"]] = {**item, "_etag": "owner"}
            return stored[item["id"]]

        async def query_items(self, query, parameters, **kwargs):
            for key, item in stored.items():
                if key.startswith(parameters[0]["value"]):
                    yield item

        async def delete_item(self, item_id, partition_key, etag, match_condition, **kwargs):
            assert item_id == partition_key and etag == stored[item_id]["_etag"]
            assert match_condition == MatchConditions.IfNotModified
            del stored[item_id]

    stored = {}
    container = Container()
    monkeypatch.setattr(isolation.PointMeasurement, "_maintenance_client", lambda self: container)
    monkeypatch.setattr(isolation.PointMeasurement, "_container", lambda self, client: client)

    async def run():
        first, second = (isolation.PointMeasurement(container, "create") for _ in range(2))
        await first.prepare(asyncio.Event())
        with pytest.raises(RuntimeError, match="already claimed"):
            await second.prepare(asyncio.Event())
        await second.cleanup()
        with pytest.raises(RuntimeError, match="already claimed"):
            await helper.inspect_namespace(container, namespace, sweep=True)
        assert len(stored) == 1
        await first.cleanup()
        await second.prepare(asyncio.Event())
        await second.cleanup()
        assert not stored

    asyncio.run(run())


def test_external_inventory_deletes_sent_ids_without_namespace_queries(modules, monkeypatch):
    from azure.cosmos.exceptions import CosmosResourceNotFoundError
    isolation = importlib.import_module("workload_isolation")
    monkeypatch.setattr(isolation.config, "WORKLOAD_OWNED_INVENTORY", "external")
    monkeypatch.setattr(isolation.config, "WORKLOAD_ITEM_NAMESPACE", "a" * 32)
    monkeypatch.setattr(isolation, "restoration_config", lambda environ, confirmed: {})
    monkeypatch.setattr(isolation, "load_manifest", lambda path, selected: {"namespace": "a" * 32})
    deleted = []

    class Maintenance:
        async def read(self, **kwargs):
            return {"partitionKey": {"paths": ["/id"]}}

        def query_items(self, *args, **kwargs):
            raise AssertionError("the measured process must not query its namespace")

        async def create_item(self, item, **kwargs):
            return {**item, "_etag": "claim"}

        async def delete_item(self, item_id, partition_key, **kwargs):
            assert partition_key == item_id
            if kwargs.get("etag") == "claim":
                return
            deleted.append(item_id)
            if item_id.endswith("-1"):
                raise CosmosResourceNotFoundError(message="the create never landed")

    class Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

    async def run():
        point = isolation.PointMeasurement(Mock(), "create")
        ids = iter(range(3))
        point._new_item = lambda: {"id": f"{point.prefix}{next(ids)}"}
        point._maintenance_client = Client
        point._container = lambda client: Maintenance()
        await point.prepare(asyncio.Event())
        for _ in range(3):
            point._prepare_call({})  # sent, acknowledged or not
        await point.cleanup()
        assert deleted == [f"{point.prefix}{i}" for i in range(3)]

    asyncio.run(run())


def test_sent_ids_keep_order_and_leave_full_chunks_untracked(modules):
    isolation = importlib.import_module("workload_isolation")
    sent = isolation._SentIds()
    count = isolation._SentIds._CHUNK * 2 + 5
    for i in range(count):
        sent.append(f"id-{i}")
    gc.collect()
    assert list(sent) == [f"id-{i}" for i in range(count)]
    assert len(sent._sealed) == 2
    assert not any(gc.is_tracked(chunk) for chunk in sent._sealed)


def _owned_delete_point(isolation, monkeypatch, deleted, count):
    monkeypatch.setattr(isolation.config, "WORKLOAD_OWNED_INVENTORY", "external")
    monkeypatch.setattr(isolation.config, "WORKLOAD_ITEM_NAMESPACE", "a" * 32)
    monkeypatch.setattr(isolation.config, "WORKLOAD_DELETE_ITEM_COUNT", count)
    monkeypatch.setattr(isolation, "restoration_config", lambda environ, confirmed: {})
    monkeypatch.setattr(isolation, "load_manifest", lambda path, selected: {"namespace": "a" * 32})

    class Maintenance:
        async def read(self, **kwargs):
            return {"partitionKey": {"paths": ["/id"]}}

        async def create_item(self, item, **kwargs):
            return {**item, "_etag": "claim"}

        async def delete_item(self, item_id, partition_key, **kwargs):
            if kwargs.get("etag") == "claim":
                return
            deleted.append(item_id)

    class Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

    point = isolation.PointMeasurement(Mock(), "delete")
    ids = iter(range(count))
    point._new_item = lambda: {"id": f"{point.prefix}{next(ids)}"}
    point._maintenance_client = Client
    point._container = lambda client: Maintenance()
    return point


@pytest.mark.parametrize("seal", [False, True])
def test_delete_pool_seal_untracks_pool_and_keeps_exhaustion_and_cleanup(modules, monkeypatch, seal):
    isolation = importlib.import_module("workload_isolation")
    monkeypatch.setattr(isolation.config, "WORKLOAD_DELETE_POOL_SEAL", seal)
    deleted = []

    async def run():
        point = _owned_delete_point(isolation, monkeypatch, deleted, 4)
        await point.prepare(asyncio.Event())
        expected = [f"{point.prefix}{i}" for i in range(4)]
        gc.collect()
        state = point.pool_state()
        assert list(point.items) == expected
        assert state["pool_type"] == ("tuple" if seal else "list")
        assert state["pool_tracked"] is (not seal)
        assert state["existing_ids_len"] == (0 if seal else 4)
        issued = [point._prepare_call({})[1][0] for _ in range(4)]
        assert issued == expected
        with pytest.raises(RuntimeError, match="delete pool exhausted"):
            point._prepare_call({})
        await point.cleanup()
        assert deleted == expected

    asyncio.run(run())


def test_op_timing_records_only_measured_calls_on_one_clock(modules, monkeypatch, tmp_path):
    workload = importlib.import_module("workload")
    isolation = importlib.import_module("workload_isolation")
    path = tmp_path / "ops.bin"
    monkeypatch.setattr(isolation.config, "WORKLOAD_OP_TIMING_FILE", str(path))
    monkeypatch.setattr(isolation.config, "WORKLOAD_POOL_GC_CHECK", True)
    stats = modules["perf_stats"].Stats()
    timers, calls = [], []
    _bounded_run_settings(monkeypatch, workload, 2, 0.0)

    async def run():
        _capture_measurement_timer(monkeypatch, asyncio.get_running_loop(), timers)

        class Container:
            async def delete_item(self, item, partition_key, **kwargs):
                calls.append(item)
                await asyncio.sleep(0)
                if len(calls) == 10:
                    timers[0]()

        point = isolation.PointMeasurement(Container(), "delete")
        point.items = tuple(str(i) for i in range(50))
        point.expected_items = len(point.items)
        await workload._run_bounded_operations(point, stats, Mock(), asyncio.Event(), Mock())
        return point

    point = asyncio.run(run())
    raw = path.read_bytes()
    header_line, body = raw.split(b"\n", 1)
    header = json.loads(header_line)
    times = array.array("q")
    times.frombytes(body)
    measured = len(calls) - 3
    assert header["calls"] == measured == len(times) // 3 and point._op_times is None
    assert header["after_full_collect"]["pool_tracked"] is False
    assert header["after_full_collect"]["pool_type"] == "tuple"
    rows = [times[i:i + 3] for i in range(0, len(times), 3)]
    assert all(header["window_start_ns"] <= start <= end and ok == 1 for start, end, ok in rows)


def test_op_detail_pairs_each_measured_call_with_its_result(modules, monkeypatch, tmp_path):
    from types import SimpleNamespace
    workload = importlib.import_module("workload")
    isolation = importlib.import_module("workload_isolation")
    path = tmp_path / "ops.bin"
    monkeypatch.setattr(isolation.config, "WORKLOAD_OP_TIMING_FILE", str(path))
    monkeypatch.setattr(isolation.config, "WORKLOAD_OP_DETAIL", True)
    stats = modules["perf_stats"].Stats()
    timers, calls = [], []
    _bounded_run_settings(monkeypatch, workload, 2, 0.0)
    act = "0123abcd-0000-4000-8000-{:012d}"

    class Result(dict):
        def __init__(self, headers, diagnostics):
            super().__init__()
            self._headers = headers
            if diagnostics is not None:
                self.diagnostics = diagnostics

        def get_response_headers(self):
            return self._headers

    async def run():
        _capture_measurement_timer(monkeypatch, asyncio.get_running_loop(), timers)

        class Container:
            async def delete_item(self, item, partition_key, **kwargs):
                assert "response_hook" not in kwargs
                n = int(item)
                calls.append(n)
                await asyncio.sleep(0)
                headers = {"x-ms-request-duration-ms": f"{n}.25", "x-ms-request-charge": "5"}
                diagnostics = None
                if n % 4 != 1:
                    diagnostics = SimpleNamespace(
                        activity_id=act.format(n), duration_ms=n + 2.5, request_count=1 + n % 3)
                if n % 4 == 2:
                    del headers["x-ms-request-duration-ms"]
                await asyncio.sleep(0)
                if len(calls) == 13:
                    timers[0]()
                # Mirrors a call that returns no result to read.
                return None if n % 4 == 3 else Result(headers, diagnostics)

        point = isolation.PointMeasurement(Container(), "delete")
        point.items = tuple(str(i) for i in range(60))
        point.expected_items = len(point.items)
        await workload._run_bounded_operations(point, stats, Mock(), asyncio.Event(), Mock())
        return point

    point = asyncio.run(run())
    times = array.array("q")
    times.frombytes(path.read_bytes().split(b"\n", 1)[1])
    header_line, body = (tmp_path / "ops.bin.detail").read_bytes().split(b"\n", 1)
    header = json.loads(header_line)
    n = header["calls"]
    detail = array.array("q")
    detail.frombytes(body[:n * 24])
    activity = body[n * 24:]
    assert n == len(times) // 3 == len(calls) - 3 and len(activity) == 16 * n
    assert header["fields"] == ["server_us", "sdk_us", "requests"] and point._op_detail is None
    # Rows follow completion order; each row identifies its call by server time or activity ID.
    kinds = []
    for i in range(n):
        server_us, sdk_us, requests = detail[3 * i:3 * i + 3]
        act_bytes = activity[16 * i:16 * i + 16]
        if act_bytes != bytes(16):
            call = int(act_bytes.hex()[-12:])
            assert (sdk_us, requests) == ((call + 2) * 1000 + 500, 1 + call % 3)
            assert server_us == (-1 if call % 4 == 2 else call * 1000 + 250)
        else:
            assert sdk_us == requests == -1
            call = (server_us - 250) // 1000 if server_us != -1 else None
            assert call is None or call % 4 == 1
        kinds.append(call % 4 if call is not None else 3)
    counts = header["counts"]
    assert counts["no_result_call"] == kinds.count(3) > 0
    assert counts["missing_server_ms"] == kinds.count(2) > 0
    assert counts["missing_diagnostics"] == kinds.count(1) > 0
    assert counts["parse_errors"] == 0
    # The RU and server time come from the same result headers.
    assert stats._server_histograms[point.label].total_count >= kinds.count(0) + kinds.count(1)

@pytest.mark.parametrize("sweep", [False, True])
def test_owned_items_helper_checks_and_sweeps_only_the_namespace(order_restoration, sweep):
    from azure.core import MatchConditions
    utils, _, _ = order_restoration
    helper = importlib.import_module("profiling_owned_items")
    owned = [{**utils.create_random_item(), "_etag": f"etag-{i}"} for i in range(2)]

    class Container:
        def __init__(self, items):
            self.items = {item["id"]: dict(item) for item in items}
            self.deleted = []

        async def read(self, **kwargs):
            return {"partitionKey": {"paths": ["/id"]}}

        async def create_item(self, item, **kwargs):
            self.items[item["id"]] = {**item, "_etag": "claim"}
            return self.items[item["id"]]

        async def query_items(self, query, parameters, **kwargs):
            for item in list(self.items.values()):
                if item["id"].startswith(parameters[0]["value"]):
                    yield dict(item)

        async def delete_item(self, item_id, *, partition_key, etag, match_condition):
            assert partition_key == item_id and etag == self.items[item_id]["_etag"]
            assert match_condition == MatchConditions.IfNotModified
            if etag != "claim":
                self.deleted.append(item_id)
            del self.items[item_id]

    async def run():
        assert await helper.inspect_namespace(Container([]), "a" * 32, sweep=sweep) == {
            "status": "verified", "mode": "sweep" if sweep else "check-empty", "found": 0, "deleted": 0,
        }
        tampered = Container([*owned, {**utils.create_random_item(), "customerId": "x", "_etag": "t"}])
        with pytest.raises(ValueError, match="Cannot safely identify"):
            await helper.inspect_namespace(tampered, "a" * 32, sweep=sweep)
        assert tampered.deleted == []
        container = Container([*owned, {"id": "order-1", "_etag": "baseline"}])
        if not sweep:
            with pytest.raises(RuntimeError, match="not empty"):
                await helper.inspect_namespace(container, "a" * 32, sweep=False)
            assert container.deleted == []
            return
        result = await helper.inspect_namespace(container, "a" * 32, sweep=True)
        assert result == {"status": "verified", "mode": "sweep", "found": 2, "deleted": 2}
        assert set(container.items) == {"order-1"}

    asyncio.run(run())


@pytest.fixture
def query_suite(modules):
    queries = importlib.import_module("workload_queries")
    ordered = [{"id": f"product-{i:04d}", "tenantId": f"tenant-{i % 4}", "priceCents": i} for i in range(1000)]
    aggregate = [499500]
    ranked = [{"id": row["id"], "tenantId": row["tenantId"]} for row in ordered[:20]]
    parameters = {
        "cross_partition": {"@minPriceCents": 0},
        "aggregate": {},
        "full_text": {"@term": "travel"},
        "vector": {"@vector": [1.0, 0.0, 0.0]},
        "hybrid": {"@term": "travel", "@vector": [1.0, 0.0, 0.0]},
        "single_tenant": {"@tenantId": "tenant-1", "@minPriceCents": 900},
        "cross_filter": {"@minPriceCents": 900},
        "distinct": {},
        "offset_limit": {},
    }
    results = {
        "cross_partition": ordered,
        "aggregate": aggregate,
        "full_text": ranked,
        "vector": ranked,
        "hybrid": ranked,
        "single_tenant": [row for row in ordered if row["tenantId"] == "tenant-1" and row["priceCents"] >= 900],
        "cross_filter": [row for row in ordered if row["priceCents"] >= 900],
        "distinct": [f"tenant-{i}" for i in range(4)],
        "offset_limit": ordered[500:600],
    }
    ordered_names = ("cross_partition", "offset_limit")
    ranked_names = ("full_text", "vector", "hybrid")
    manifest = {
        "version": 1,
        "target": {"endpoint": "https://unused.invalid", "database": "query-db", "container": "products"},
        "expected_driver_commit": "b" * 40,
        "dataset": {"id": "offline-fixture-v1", "sha256": queries.fingerprint(ordered), "item_count": 1000},
        "query_timeout_seconds": 30,
        "query_options": {"max_item_count": 100, "full_text_score_scope": "Global"},
        "container_properties": {
            "partitionKey": {"paths": ["/tenantId"]},
            "indexingPolicy": {
                "indexingMode": "consistent",
                "includedPaths": [{"path": "/*"}],
                "fullTextIndexes": [{"path": "/text"}],
                "vectorIndexes": [{"path": "/embedding", "type": "flat"}],
                "compositeIndexes": [
                    [{"path": "/priceCents", "order": "ascending"}, {"path": "/id", "order": "ascending"}]
                ],
            },
            "vectorEmbeddingPolicy": {
                "vectorEmbeddings": [
                    {
                        "path": "/embedding",
                        "dimensions": 3,
                        "dataType": "float32",
                        "distanceFunction": "cosine",
                    }
                ]
            },
            "fullTextPolicy": {"defaultLanguage": "en-US", "fullTextPaths": [{"path": "/text", "language": "en-US"}]},
        },
        "scenarios": {
            name: {
                "parameters": parameters[name],
                "expected": {
                    "count": len(rows),
                    **(
                        {
                            "mode": "ordered" if name in ordered_names else "unordered",
                            "sha256": queries.result_fingerprint(rows, ordered=name in ordered_names),
                        }
                        if name not in ranked_names
                        else {"mode": "rank_groups", "groups": [[row] for row in rows]}
                    ),
                },
            }
            for name, rows in results.items()
        },
    }
    return queries, manifest, results


@pytest.mark.parametrize(
    "name",
    [
        "cross_partition", "aggregate", "full_text", "vector", "hybrid",
        "single_tenant", "cross_filter", "distinct", "offset_limit",
    ],
)
def test_query_scenarios_validate_complete_results(query_suite, name):
    queries, manifest, results = query_suite
    scenario = queries.QueryScenario(manifest, name, manifest["target"])
    scenario.validate(results[name])
    assert "enable_cross_partition_query" not in scenario.kwargs
    if name == "single_tenant":
        assert scenario.kwargs["partition_key"] == "tenant-1"
    else:
        assert "partition_key" not in scenario.kwargs
    with pytest.raises(ValueError, match="result count"):
        scenario.validate([])
    if name == "aggregate":
        changed = [results[name][0] + 1]
    elif name == "distinct":
        changed = ["wrong", *results[name][1:]]
    else:
        changed = [dict(row) for row in results[name]]
        changed[0]["id"] = "wrong"
    with pytest.raises(ValueError, match="reference|ranking"):
        scenario.validate(changed)


@pytest.mark.parametrize(
    "defect",
    [
        "target",
        "driver",
        "vector_dimensions",
        "parameter",
        "policies",
        "timeout",
        "options",
        "count",
        "duplicate_reference",
        "hybrid_inputs",
        "offset_count",
        "tenant",
    ],
)
def test_query_manifest_rejects_incompatible_inputs(query_suite, defect):
    queries, manifest, _ = query_suite
    if defect == "target":
        manifest["target"]["container"] = "orders"
    elif defect == "driver":
        manifest["expected_driver_commit"] = "unknown"
    elif defect == "vector_dimensions":
        manifest["scenarios"]["vector"]["parameters"]["@vector"] = [1]
    elif defect == "parameter":
        manifest["scenarios"]["aggregate"]["parameters"] = {"@ignored": 1}
    elif defect == "policies":
        manifest["container_properties"]["indexingPolicy"]["compositeIndexes"] = []
    elif defect == "timeout":
        manifest["query_timeout_seconds"] = float("nan")
    elif defect == "options":
        manifest["query_options"]["full_text_score_scope"] = "default"
    elif defect == "count":
        manifest["scenarios"]["cross_partition"]["expected"]["count"] = 0
    elif defect == "duplicate_reference":
        groups = manifest["scenarios"]["full_text"]["expected"]["groups"]
        groups[-1] = groups[0]
    elif defect == "offset_count":
        manifest["scenarios"]["offset_limit"]["expected"]["count"] = 99
    elif defect == "tenant":
        manifest["scenarios"]["single_tenant"]["parameters"]["@tenantId"] = ""
    else:
        manifest["scenarios"]["hybrid"]["parameters"]["@term"] = "different"
    with pytest.raises(ValueError):
        queries.QueryScenario(
            manifest,
            "aggregate",
            {
                "endpoint": "https://unused.invalid",
                "database": "query-db",
                "container": "products",
            },
        )


def test_query_ranking_ties_and_explicit_recall(query_suite):
    queries, manifest, results = query_suite
    expected = manifest["scenarios"]["full_text"]["expected"]
    expected["groups"] = [results["full_text"][:2], *expected["groups"][2:]]
    scenario = queries.QueryScenario(manifest, "full_text", manifest["target"])
    swapped = [results["full_text"][1], results["full_text"][0], *results["full_text"][2:]]
    scenario.validate(swapped)
    with pytest.raises(ValueError, match="ranking"):
        scenario.validate(list(reversed(swapped)))
    with pytest.raises(ValueError, match="duplicate"):
        scenario.validate([swapped[0], *swapped[:-1]])
    manifest["scenarios"]["vector"]["expected"].update(mode="recall", minimum_recall=0.95)
    vector = queries.QueryScenario(manifest, "vector", manifest["target"])
    replacement = {"id": "other", "tenantId": "tenant-0"}
    vector.validate([replacement, *results["vector"][1:]])
    with pytest.raises(ValueError, match="recall"):
        vector.validate([replacement, {"id": "other-2", "tenantId": "tenant-0"}, *results["vector"][2:]])


def _query_reply(kwargs, headers):
    """Deliver one service reply's headers the way the query workload reads them.

    A ``response_hook`` receives the headers directly; otherwise the workload's
    binding wrapper passes each reply to the current reply observer.
    """
    hook = kwargs.get("response_hook")
    if hook is not None:
        hook(headers, None)
        return
    observer = importlib.import_module("perf_backend_counters").reply_observer.get()
    if observer is not None:
        observer((200, 0, headers, b"", (1, None)))


@pytest.mark.parametrize("driver_query", [True], indirect=True, ids=["async"])
@pytest.mark.parametrize("name", ["aggregate", "vector"])
def test_query_workload_consumes_real_sdk_pager_and_binding_replies(modules, query_suite, driver_query, name):
    from types import SimpleNamespace

    queries, manifest, results = query_suite
    scenario = queries.QueryScenario(manifest, name, manifest["target"])
    rows = results[name]
    driver_query.pages = [[], rows[:1], [], rows[1:], None]
    driver_query.resumable = False
    counters = importlib.import_module("perf_backend_counters")
    assert counters.install_binding_wrapper(
        SimpleNamespace(client_connection=driver_query.connection), True) == "ItemOperationClient"
    point = queries.QueryMeasurement(driver_query.proxy, scenario)
    stats = modules["perf_stats"].Stats()
    asyncio.run(point.run(stats))
    asyncio.run(point.run(stats))
    summary = stats.drain_all()[0][0]
    # Four replies per query carry a 2 RU charge; the exhausted fifth reply has no headers.
    assert summary["count"] == summary["ru_count"] == 2
    assert summary["ru_sum"] == 16
    assert summary["query_counts"]["response_hooks"] == 8
    assert summary["query_counts"]["items"] == 2 * len(rows)
    assert summary["query_counts"]["public_pages"] == (2 if name == "aggregate" else 4)
    assert summary["query_counts"]["empty_public_pages"] == 0
    assert len(driver_query.calls) == 10
    assert len({id(cursor) for _, cursor, _ in driver_query.calls}) == 2


def test_bounded_window_does_not_wait_for_a_delayed_timer_callback(modules, monkeypatch):
    from types import SimpleNamespace

    workload = importlib.import_module("workload")
    clock, calls = [0.0], []
    reporter = Mock()
    stats = modules["perf_stats"].Stats()

    async def operation(population):
        calls.append(population)
        if len(calls) > 4:
            pytest.fail("A new query started after the measurement deadline")
        population.record("QueryItems", 1)
        if len(calls) == 4:
            clock[0] = 61.0

    monkeypatch.setattr(workload, "WORKLOAD_MEASUREMENT_SECONDS", 60)
    monkeypatch.setattr(workload, "WORKLOAD_LOOP_LAG_MONITOR", False)
    monkeypatch.setattr(workload, "_maybe_freeze_gc", lambda logger: None)

    async def run():
        loop = asyncio.get_running_loop()
        monkeypatch.setattr(loop, "time", lambda: clock[0])
        monkeypatch.setattr(loop, "call_later", lambda *args: Mock())
        await workload._run_bounded_operations(
            SimpleNamespace(operation="query", label="QueryItems", run=operation),
            stats,
            reporter,
            asyncio.Event(),
            Mock(),
        )

    asyncio.run(run())
    assert len(calls) == 4 and calls[-1] is stats
    reporter.finish_measurement.assert_called_once()


@pytest.mark.parametrize("destination", ["same", "same_alias", "separate"])
def test_query_reporting_cannot_modify_the_corpus(modules, query_suite, monkeypatch, destination):
    queries, manifest, _ = query_suite
    scenario = queries.QueryScenario(manifest, "aggregate", manifest["target"])
    workload = importlib.import_module("workload")
    monkeypatch.setattr(workload, "WORKLOAD_OPERATIONS", {"query"})
    monkeypatch.setattr(workload, "WORKLOAD_MEASUREMENT_SECONDS", 60)
    monkeypatch.setattr(workload, "WORKLOAD_READ_MEASUREMENT_SECONDS", 0)
    monkeypatch.setenv("PERF_ENABLED", "true")
    monkeypatch.setattr(
        workload,
        "get_perf_config",
        lambda: {
            "enabled": True,
            "results_endpoint": (
                "https://UNUSED.invalid:443/" if destination == "same_alias" else manifest["target"]["endpoint"]
            ),
            "results_database": manifest["target"]["database"],
            "results_container": "results" if destination == "separate" else manifest["target"]["container"],
        },
    )
    monkeypatch.setattr(queries, "build_identity", lambda expected: {"driver_commit": expected})
    if destination == "separate":
        _, reporter = workload._start_reporter(scenario)
        assert reporter._client is reporter._thread is None
    else:
        with pytest.raises(ValueError, match="corpus container"):
            workload._start_reporter(scenario)


@pytest.mark.parametrize("expose_empty", [True, False])
@pytest.mark.parametrize("failure", [None, "no_hook", "missing_ru", "invalid_ru", "result", "fetch", "timeout"])
def test_query_pages_and_whole_query_ru_are_not_point_samples(
    modules,
    query_suite,
    monkeypatch,
    failure,
    expose_empty,
):
    queries, manifest, results = query_suite
    scenario = queries.QueryScenario(manifest, "vector", manifest["target"])
    calls = []

    class Pager:
        @property
        def continuation_token(self):
            pytest.fail("The workload must not read a non-bookmarkable query's token")

        async def by_page(self):
            if failure == "timeout":
                await asyncio.sleep(10)
            for block in ([], results["vector"][:7], results["vector"][7:]):
                if failure == "fetch" and block:
                    raise RuntimeError("fetch failed")
                if failure != "no_hook":
                    _query_reply(
                        calls[-1],
                        (
                            {"x-ms-session-token": "session"}
                            if failure == "missing_ru"
                            else {"x-ms-request-charge": "nan" if failure == "invalid_ru" else "2.5"}
                        ),
                    )

                async def rows(values):
                    for row in values:
                        yield {"id": "wrong", "tenantId": "tenant-0"} if failure == "result" else row

                if block or expose_empty:
                    yield rows(block)

    class Container:
        def query_items(self, **kwargs):
            calls.append(kwargs)
            return Pager()

    point = queries.QueryMeasurement(Container(), scenario)
    stats = modules["perf_stats"].Stats()
    if failure == "timeout":
        scenario.timeout = 0.001
    if failure:
        with pytest.raises((ValueError, RuntimeError, asyncio.TimeoutError)):
            asyncio.run(point.run(stats))
        summary = stats.drain_all()[0][0]
        assert summary["count"] == summary["ru_count"] == 0 and summary["errors"] == 1
    else:
        asyncio.run(point.run(stats))
        asyncio.run(point.run(stats))
        assert len(calls) == 2 and not any("response_hook" in call for call in calls)
        summary = stats.drain_all()[0][0]
        assert summary["count"] == summary["ru_count"] == 2
        assert summary["ru_sum"] == 15 and summary["mean_ru"] == 7.5
        assert summary["query_counts"] == {
            "completed": 2,
            "items": 40,
            "public_pages": 6 if expose_empty else 4,
            "empty_public_pages": 2 if expose_empty else 0,
            "response_hooks": 6,
        }
        assert stats.drain_all() == ([], [])


@pytest.mark.parametrize("wrong_row", [False, True])
def test_query_response_hook_off_keeps_validation_and_leaves_ru_unavailable(
    modules, query_suite, monkeypatch, wrong_row
):
    queries, manifest, results = query_suite
    monkeypatch.setattr(queries.config, "RESPONSE_HOOK", "off")
    scenario = queries.QueryScenario(manifest, "vector", manifest["target"])
    calls = []

    class Container:
        def query_items(self, **kwargs):
            calls.append(kwargs)

            class Pager:
                async def by_page(self):
                    async def rows():
                        for row in results["vector"]:
                            yield {"id": "wrong", "tenantId": "tenant-0"} if wrong_row else row

                    yield rows()

            return Pager()

    stats = modules["perf_stats"].Stats()
    run = queries.QueryMeasurement(Container(), scenario).run(stats)
    if wrong_row:
        with pytest.raises(ValueError):
            asyncio.run(run)
        assert stats.drain_all()[0][0]["errors"] == 1
        return
    asyncio.run(run)
    assert "response_hook" not in calls[0]
    summary = stats.drain_all()[0][0]
    assert summary["count"] == 1 and summary["ru_count"] == 0 and summary["errors"] == 0
    assert summary["query_counts"]["response_hooks"] == 0


@pytest.mark.parametrize("hook", ["on", "off"])
@pytest.mark.parametrize("headers", [{"x-ms-request-charge": "1.5", "x-ms-request-duration-ms": "2"}, None])
def test_point_charge_comes_from_result_headers_only_when_recording_is_on(modules, monkeypatch, hook, headers):
    utils = modules["workload_utils"]
    monkeypatch.setattr(utils._workload_configs, "RESPONSE_HOOK", hook)
    stats = modules["perf_stats"].Stats()

    class Result(dict):
        def get_response_headers(self):
            return headers

    async def read_item(**kwargs):
        assert "response_hook" not in kwargs
        # A result without headers (for example None) leaves RU unavailable.
        return Result() if headers is not None else None

    asyncio.run(utils._timed_call_async("read", stats, read_item))
    summary = stats.drain_all()[0][0]
    recorded = hook == "on" and headers is not None
    assert summary["count"] == 1 and summary["ru_count"] == (1 if recorded else 0)
    assert summary["ru_sum"] == (1.5 if recorded else 0)


@pytest.mark.parametrize("page_size", [500, 1000])
def test_query_ordered_scenario_requires_real_multi_page_consumption(modules, query_suite, page_size):
    queries, manifest, results = query_suite
    scenario = queries.QueryScenario(manifest, "cross_partition", manifest["target"])

    class Container:
        def query_items(self, **kwargs):
            class Pager:
                async def by_page(self):
                    for start in range(0, 1000, page_size):
                        _query_reply(kwargs, {"x-ms-request-charge": "1"})

                        async def items(offset):
                            for row in results["cross_partition"][offset : offset + page_size]:
                                yield row

                        yield items(start)

            return Pager()

    stats = modules["perf_stats"].Stats()
    run = queries.QueryMeasurement(Container(), scenario).run(stats)
    if page_size == 1000:
        with pytest.raises(ValueError, match="multiple public pages"):
            asyncio.run(run)
    else:
        asyncio.run(run)
        assert stats.drain_all()[0][0]["query_counts"]["public_pages"] == 2


@pytest.mark.parametrize("failure", [None, "warmup", "measured", "policy", "close", "hook_off"])
def test_bounded_query_lifecycle_preserves_point_option(
    modules,
    query_suite,
    monkeypatch,
    tmp_path,
    failure,
):

    queries, manifest, results = query_suite
    workload = importlib.import_module("workload")
    events, timers = [], []
    path = tmp_path / "suite.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    for name, value in {
        "COSMOS_URI": manifest["target"]["endpoint"],
        "COSMOS_DATABASE": "query-db",
        "COSMOS_CONTAINER": "products",
    }.items():
        monkeypatch.setattr(queries.config, name, value)
    if failure == "hook_off":
        monkeypatch.setattr(queries.config, "RESPONSE_HOOK", "off")
    monkeypatch.setattr(queries, "build_identity", lambda expected: {"driver_commit": expected})
    monkeypatch.setattr(
        workload,
        "get_perf_config",
        lambda: {
            "enabled": True,
            "results_endpoint": "https://unused.invalid",
            "results_database": "results-db",
            "results_container": "results",
            "report_interval": 15,
            "workload_id": "queries-aggregate-test",
            "commit_sha": "a" * 40,
            "driver_commit": "b" * 40,
        },
    )
    rows = Rows()

    def connect(reporter):
        assert events[-1] == "close"
        reporter._container = rows
        events.append("report")

    monkeypatch.setattr(modules["perf_reporter"].PerfReporter, "_ensure_container", connect)

    class Client:
        def __init__(self, *args, **kwargs):
            self.queries = 0
            events.append("construct")

        async def __aenter__(self):
            events.append("enter")
            return self

        async def __aexit__(self, *args):
            events.append("close")
            if failure == "close":
                raise RuntimeError("close failed")

        def get_database_client(self, name):
            return self

        def get_container_client(self, name):
            return self

        async def read(self, **kwargs):
            events.append("policy")
            return {} if failure == "policy" else manifest["container_properties"]

        def query_items(self, **kwargs):
            self.queries += 1
            assert not rows.rows
            assert bool(timers) == (self.queries > 3)
            events.append("query")
            owner = self

            class Pager:
                async def by_page(self):
                    if failure == "warmup" and owner.queries == 1 or failure == "measured" and owner.queries == 4:
                        raise RuntimeError("query failed")
                    _query_reply(kwargs, {"x-ms-request-charge": "4"})

                    async def items():
                        yield results["aggregate"][0]

                    yield items()
                    if owner.queries == 4:
                        timers[0]()

            return Pager()

    for name, value in {
        "AsyncClient": Client,
        "WORKLOAD_MEASUREMENT_SECONDS": 60,
        "WORKLOAD_READ_MEASUREMENT_SECONDS": 0,
        "WORKLOAD_OPERATIONS": {"query"},
        "WORKLOAD_QUERY_MANIFEST": str(path),
        "WORKLOAD_QUERY_SCENARIO": "aggregate",
        "CONCURRENT_REQUESTS": 1,
        "WORKLOAD_ARRIVAL_RATE": 0,
        "WORKLOAD_MANAGE_CLIENT_LIFECYCLE": True,
        "WORKLOAD_LOOP_LAG_MONITOR": False,
        "_install_async_stop": lambda event: None,
        "_wrap_backend_for_counting": lambda *args, **kwargs: None,
        "_maybe_freeze_gc": lambda logger: None,
    }.items():
        monkeypatch.setattr(workload, name, value)
    original_sleep = asyncio.sleep

    async def skip_setup_sleep(delay):
        await original_sleep(0)

    monkeypatch.setattr(workload.asyncio, "sleep", skip_setup_sleep)

    async def run():
        loop = asyncio.get_running_loop()
        original_call_later = loop.call_later

        def schedule(seconds, callback, *args, **kwargs):
            if seconds != 60:
                return original_call_later(seconds, callback, *args, **kwargs)
            assert events.count("query") == 3
            timers.append(callback)
            return Mock()

        monkeypatch.setattr(loop, "call_later", schedule)
        await workload.run_workload_async("test", Mock())

    if failure not in (None, "hook_off"):
        with pytest.raises((RuntimeError, ValueError), match="query failed|policies|close failed"):
            asyncio.run(run())
        assert rows.rows == [] and "close" in events
    else:
        asyncio.run(run())
        assert events == ["construct", "enter", "policy", "query", "query", "query", "query", "close", "report"]
        row, done = rows.rows
        assert row["count"] == done["total_count"] == 1
        # Hook off: RU is unavailable (no samples), not zero RU per query.
        assert (row["ru_count"], row["ru_sum"]) == ((0, 0) if failure == "hook_off" else (1, 4))
        assert row["query_measurement"]["execution_settings"]["response_hook"] == ("off" if failure else "on")
        assert row["query_counts"]["items"] == 1
        assert row["duration_kind"] == "whole_query" and row["warmup_count"] == 3
        assert row["query_tail_support"]["p99_under_sampled"]
        assert row["query_measurement"]["scenario"] == "aggregate"
        assert done["query_measurement"] == row["query_measurement"]
        assert "measurement_item_namespace" not in row


@pytest.mark.parametrize(
    "changes",
    [
        {},
        {"COSMOS_CONCURRENT_QUERIES": "2"},
        {"WORKLOAD_QUERY_MANIFEST": ""},
        {"WORKLOAD_QUERY_SCENARIO": ""},
        {"COSMOS_PARTITION_KEY": "id"},
        {"WORKLOAD_MEASUREMENT_MANIFEST": "ownership.json"},
        {"WORKLOAD_OPERATIONS": "read"},
        {"WORKLOAD_MEASUREMENT_SECONDS": "0"},
    ],
)
def test_bounded_query_configuration_uses_same_serial_option(modules, monkeypatch, changes):
    for name, value in {
        "WORKLOAD_MEASUREMENT_SECONDS": "60",
        "WORKLOAD_READ_MEASUREMENT_SECONDS": "0",
        "WORKLOAD_OPERATIONS": "query",
        "COSMOS_CONCURRENT_REQUESTS": "1",
        "COSMOS_CONCURRENT_QUERIES": "1",
        "COSMOS_PARTITION_KEY": "tenantId",
        "WORKLOAD_NUM_CLIENTS": "1",
        "WORKLOAD_MIX": "",
        "WORKLOAD_ARRIVAL_RATE": "0",
        "WORKLOAD_USE_SYNC": "false",
        "WORKLOAD_USE_PROXY": "false",
        "WORKLOAD_MANAGE_CLIENT_LIFECYCLE": "true",
        "WORKLOAD_DOC_PROFILE": "default",
        "WORKLOAD_ITEM_NAMESPACE": "",
        "WORKLOAD_MEASUREMENT_MANIFEST": "",
        "WORKLOAD_QUERY_MANIFEST": "suite.json",
        "WORKLOAD_QUERY_SCENARIO": "aggregate",
        **changes,
    }.items():
        monkeypatch.setenv(name, value)
    if changes:
        with pytest.raises(ValueError):
            runpy.run_path(str(WORKLOADS / "workload_configs.py"))
    else:
        config = runpy.run_path(str(WORKLOADS / "workload_configs.py"))
        assert config["WORKLOAD_OPERATIONS"] == {"query"} and config["WORKLOAD_MEASUREMENT_SECONDS"] == 60


@pytest.mark.parametrize(
    "changes, accepted",
    [
        ({"COSMOS_CONCURRENT_REQUESTS": "32"}, True),
        ({"COSMOS_CONCURRENT_REQUESTS": "64"}, True),
        ({"WORKLOAD_ARRIVAL_RATE": "250"}, True),
        ({"WORKLOAD_ARRIVAL_RATE": "250", "COSMOS_CONCURRENT_REQUESTS": "32"}, False),
        ({"COSMOS_CONCURRENT_REQUESTS": None}, False),
    ],
)
def test_bounded_query_configuration_accepts_slots_and_fixed_rate(modules, monkeypatch, changes, accepted):
    for name, value in {
        "WORKLOAD_MEASUREMENT_SECONDS": "60",
        "WORKLOAD_READ_MEASUREMENT_SECONDS": "0",
        "WORKLOAD_OPERATIONS": "query",
        "COSMOS_CONCURRENT_REQUESTS": "1",
        "COSMOS_CONCURRENT_QUERIES": "1",
        "COSMOS_PARTITION_KEY": "tenantId",
        "WORKLOAD_NUM_CLIENTS": "1",
        "WORKLOAD_MIX": "",
        "WORKLOAD_ARRIVAL_RATE": "0",
        "WORKLOAD_USE_SYNC": "false",
        "WORKLOAD_USE_PROXY": "false",
        "WORKLOAD_MANAGE_CLIENT_LIFECYCLE": "true",
        "WORKLOAD_DOC_PROFILE": "default",
        "WORKLOAD_ITEM_NAMESPACE": "",
        "WORKLOAD_MEASUREMENT_MANIFEST": "",
        "WORKLOAD_QUERY_MANIFEST": "suite.json",
        "WORKLOAD_QUERY_SCENARIO": "aggregate",
        **changes,
    }.items():
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)
    if accepted:
        config = runpy.run_path(str(WORKLOADS / "workload_configs.py"))
        assert config["CONCURRENT_REQUESTS"] == int(changes.get("COSMOS_CONCURRENT_REQUESTS", "1"))
    else:
        with pytest.raises(ValueError):
            runpy.run_path(str(WORKLOADS / "workload_configs.py"))


@pytest.mark.parametrize("wrong_result", [False, True])
def test_fixed_rate_query_times_whole_query_and_validates_outside_timer(modules, query_suite, wrong_result):
    queries, manifest, results = query_suite
    scenario = queries.QueryScenario(manifest, "offset_limit", manifest["target"])
    utils = importlib.import_module("workload_utils")
    calls = []

    class Container:
        def query_items(self, **kwargs):
            calls.append(kwargs)

            class Pager:
                async def by_page(self):
                    for start in (0, 50):
                        _query_reply(kwargs, {"x-ms-request-charge": "2"})

                        async def items(offset):
                            for row in results["offset_limit"][offset : offset + 50]:
                                yield {**row, "id": "wrong"} if wrong_result and offset == 0 else row

                        yield items(start)

            return Pager()

    point = queries.QueryMeasurement(Container(), scenario)
    stats = modules["perf_stats"].Stats()
    with pytest.raises(ValueError, match="Bind"):
        point.build_call("query")
    point.bind_stats(stats)
    with pytest.raises(ValueError, match="differs"):
        point.build_call("read")

    async def run():
        stop = asyncio.Event()
        asyncio.get_running_loop().call_later(0.05, stop.set)
        await utils.run_fixed_rate(
            Container(), [], stats, {"query"}, 100, 10, stop, build_call=point.build_call,
        )

    asyncio.run(run())
    summary = stats.drain_all()[0][0]
    completed = summary["count"]
    assert completed >= 1 and len(calls) == completed
    assert all("enable_cross_partition_query" not in call and "response_hook" not in call for call in calls)
    assert summary["ru_count"] == summary["query_counts"]["completed"] == completed
    assert summary["ru_sum"] == 4 * completed
    assert summary["query_counts"]["public_pages"] == 2 * completed
    assert summary["errors"] == (completed if wrong_result else 0)


def test_query_build_identity_rejects_old_driver_and_tracks_loaded_files(query_suite, monkeypatch, tmp_path):
    from azure import cosmos
    from types import SimpleNamespace

    queries, _, _ = query_suite
    source = tmp_path / "__init__.py"
    binary = tmp_path / "_rust.pyd"
    harness = tmp_path / "workloads"
    harness.mkdir()
    harness_file = harness / "workload_queries.py"
    harness_file.write_text("harness-one", encoding="utf-8")
    monkeypatch.setattr(queries, "__file__", str(harness_file))
    source.write_text("wrapper-one", encoding="utf-8")
    binary.write_bytes(b"native-one")
    monkeypatch.setattr(cosmos, "__file__", str(source))
    monkeypatch.setattr(
        cosmos,
        "_rust",
        SimpleNamespace(
            __file__=str(binary),
            __driver_version__="b" * 40,
        ),
    )
    monkeypatch.setattr(importlib.import_module("perf_build_details"), "_locked_driver", lambda: {"version": "0"})
    with pytest.raises(ValueError, match="rebuild"):
        queries.build_identity("a" * 40)
    first = queries.build_identity("b" * 40)
    source.write_text("wrapper-two", encoding="utf-8")
    binary.write_bytes(b"native-two")
    harness_file.write_text("harness-two", encoding="utf-8")
    second = queries.build_identity("b" * 40)
    assert first["wrapper_sha256"] != second["wrapper_sha256"]
    assert first["native_sha256"] != second["native_sha256"]
    assert first["harness_sha256"] != second["harness_sha256"]
    # A unit test file next to the tools does not change the fingerprint.
    (harness / "test_tools_unit.py").write_text("test-one", encoding="utf-8")
    assert queries.build_identity("b" * 40)["harness_sha256"] == second["harness_sha256"]


@pytest.mark.parametrize("is_async", [True, False], ids=["async", "sync"])
def test_backend_counter_splits_pages_from_executes_and_feeds_the_scoped_observer(modules, monkeypatch, is_async):
    from types import SimpleNamespace

    workload = importlib.import_module("workload")
    counters = workload.backend_counters
    events, names = [], []
    reply = (200, 0, {"x-ms-request-charge": "2"}, b"{}", (1, None))

    class ItemOperationClient:
        def _send_raw(self, connection, prepared, deadline, context, *, feed_state=None, **options):
            if prepared == "fail":
                raise RuntimeError("binding failed")
            return reply

        async def _send_raw_async(self, connection, prepared, deadline, context, *, feed_state=None, **options):
            return self._send_raw(connection, prepared, deadline, context, feed_state=feed_state)

    item_client = ItemOperationClient()
    monkeypatch.setattr(counters, "set_runtime_backend", names.append)
    monkeypatch.setattr(counters, "record_execute", lambda n=1: events.append("execute"))
    monkeypatch.setattr(counters, "record_page_fetch", lambda: events.append("page"))
    workload._wrap_backend_for_counting(
        SimpleNamespace(client_connection=SimpleNamespace(item_client=item_client)), is_async, Mock())
    assert names == ["ItemOperationClient"]
    send = item_client._send_raw_async if is_async else item_client._send_raw

    def call(prepared, **kwargs):
        result = send("connection", prepared, None, None, **kwargs)
        return asyncio.run(result) if is_async else result

    seen = []
    assert call("point") is reply
    token = counters.reply_observer.set(seen.append)
    try:
        assert call("page", feed_state=object()) is reply
    finally:
        counters.reply_observer.reset(token)
    assert call("point") is reply
    with pytest.raises(RuntimeError, match="binding failed"):
        call("fail")
    # Only normal returns count, and only replies made while the observer is set reach it.
    assert events == ["execute", "page", "execute"]
    assert seen == [reply]


def test_backend_counter_without_item_client_fails(modules, monkeypatch):
    from types import SimpleNamespace

    workload = importlib.import_module("workload")
    with pytest.raises(RuntimeError, match="no item-operation client"):
        workload._wrap_backend_for_counting(SimpleNamespace(), True, Mock())


@pytest.mark.parametrize("raw,headers,summary", [
    ((200, 0, {"x-ms-request-charge": "1"}, b"", (1, "transports=[x]")), {"x-ms-request-charge": "1"}, "transports=[x]"),
    ((200, 0, {"a": "b"}, b"", (1, "transports=[x]", None)), {"a": "b"}, "transports=[x]"),
    ((200, 0, {"a": "b"}, b"", (1, None, object())), {"a": "b"}, None),
    ((200, 0, {"a": "b"}, b"", (1, None), "patch-tracking"), {"a": "b"}, None),
    (("cursor", (200, 0, {"a": "b"}, b"", (2, "s"))), {"a": "b"}, "s"),
    ((200, 0, {}, b"", (0, None)), None, None),
    ("not a reply", None, None),
])
def test_reply_helpers_read_headers_and_summary_from_binding_replies(modules, raw, headers, summary):
    counters = importlib.import_module("perf_backend_counters")
    assert counters.reply_headers(raw) == headers
    assert counters.binding_summary(raw) == summary


@pytest.mark.parametrize("fetches,binding,accepted", [(3, 1, True), (0, 100, False), (3, 0, False), (3, -1, False)])
def test_query_backend_gate_does_not_assume_one_fetch_per_query(modules, fetches, binding, accepted):
    row = measurement(
        modules,
        operation="QueryItems",
        count=100,
        duration_kind="whole_query",
        query_measurement={"scenario": "aggregate"},
        execute_calls=0,
        page_fetches=fetches,
        binding_calls=binding,
    )
    ok, _ = modules["perf_validate"].check_backend_execution(Rows([row]), "", "")
    assert ok is accepted
    point = {**row, "operation": "ReadItem", "duration_kind": "sdk_call"}
    assert not modules["perf_validate"].check_backend_execution(Rows([point]), "", "")[0]


@pytest.mark.parametrize(
    "defect",
    [
        None,
        "scenario",
        "suite",
        "build",
        "harness",
        "missing_harness",
        "options",
        "ru",
        "reused_workload_id",
        "request_regions",
        "gc",
        "loop_monitor",
        "hook_off",
        "hook_off_partial_ru",
        "hook_mixed",
    ],
)
def test_query_quality_keeps_scenarios_and_comparable_builds_separate(modules, query_suite, defect):
    from copy import deepcopy

    queries, manifest, _ = query_suite
    metadata = queries.QueryScenario(manifest, "aggregate", manifest["target"]).metadata()
    metadata["build"] = {
        "driver_commit": "b" * 40,
        "wrapper_sha256": "c" * 64,
        "native_sha256": "d" * 64,
        "harness_sha256": "f" * 64,
    }
    first = measurement(
        modules,
        workload_id="q-aggregate-driver-r1",
        operation="QueryItems",
        duration_kind="whole_query",
        query_measurement=metadata,
        query_counts={"completed": 2},
        ru_count=2,
    )
    second = deepcopy(first)
    second.update(workload_id="q-aggregate-driver-r2")
    rows = [first, second]
    if defect == "scenario":
        second["query_measurement"]["scenario"] = "vector"
    elif defect == "suite":
        second["query_measurement"]["suite_sha256"] = "e" * 64
    elif defect == "build":
        second["query_measurement"]["build"]["native_sha256"] = "e" * 64
    elif defect == "harness":
        second["query_measurement"]["build"]["harness_sha256"] = "e" * 64
    elif defect == "missing_harness":
        del first["query_measurement"]["build"]["harness_sha256"]
        del second["query_measurement"]["build"]["harness_sha256"]
    elif defect in ("request_regions", "gc", "loop_monitor"):
        settings = second["query_measurement"]["execution_settings"]
        if defect == "request_regions":
            settings["request_excluded_locations"] = ["West US"]
        else:
            field = {"gc": "gc_freeze", "loop_monitor": "loop_lag_monitor"}[defect]
            settings[field] = not settings[field]
    elif defect == "options":
        second["config_request_timeout"] = 20
    elif defect == "ru":
        second["ru_count"] = 1
    elif defect in ("hook_off", "hook_off_partial_ru"):
        for row in rows:
            row["query_measurement"]["execution_settings"]["response_hook"] = "off"
            row["ru_count"] = 0
        if defect == "hook_off_partial_ru":
            second["ru_count"] = 1
    elif defect == "hook_mixed":
        second["query_measurement"]["execution_settings"]["response_hook"] = "off"
        second["ru_count"] = 0
    elif defect == "reused_workload_id":
        extra = deepcopy(first)
        extra["query_measurement"]["scenario"] = "vector"
        rows.insert(0, extra)
    ok, lines = modules["perf_validate"].check_quality(Rows(rows), "", "")
    # Different scenarios are separate cells, so measuring more than one is not a defect.
    assert ok is (defect in (None, "hook_off", "scenario", "reused_workload_id"))
    if defect in ("scenario", "reused_workload_id"):
        assert any("'vector')" in line for line in lines)


def test_terminal_throttles_not_limited_by_error_detail_buffer(modules):
    stats = modules["perf_stats"].Stats()
    for _ in range(2005):
        stats.record_error("ReadItem", "throttled", "", 429)
    summaries, errors = stats.drain_all()
    assert summaries[0]["throttled_429"] == summaries[0]["errors"] == 2005
    assert len(errors) == 2000
    assert stats.drain_all() == ([], [])


@pytest.mark.parametrize("histogram,method", [
    ("success", "get_mean_value"),
    ("success", "get_value_at_percentile"),
    ("success", "encode"),
    ("server", "encode"),
    ("component", "encode"),
])
def test_stats_recording_continues_during_window_serialization(modules, monkeypatch, histogram, method):
    stats_module = modules["perf_stats"]
    monkeypatch.setattr(stats_module.time, "time", lambda: 1000.0)

    def record_window(stats, later=False):
        sdk_ms = 60_001 if later else 7
        stats.record_ru("ReadItem", 2 if later else 1)
        stats.record_server_ms("ReadItem", 4 if later else 2)
        stats.record("ReadItem", 3 + sdk_ms, delay_before_call_ms=3, sdk_call_ms=sdk_ms)
        stats.record_error("ReadItem", "throttled", "details", 429,
                           delay_before_call_ms=4, sdk_call_ms=5)
        stats.record("WriteItem", 2)
        stats.record_error("DeleteItem", "missing", "", 404)

    reference = stats_module.Stats()
    record_window(reference)
    expected_first = reference.drain_all()
    record_window(reference, later=True)
    expected_second = reference.drain_all()
    stats = stats_module.Stats()
    record_window(stats)
    stats.record_loop_lag(12)
    stats.record_schedule({"launched": 1})
    selected = {
        "success": stats._histograms["ReadItem"],
        "server": stats._server_histograms["ReadItem"],
        "component": stats._timings[("ReadItem", "success")]["sdk_call"]["hist"],
    }[histogram]
    original = getattr(selected, method)
    entered = threading.Event()
    release = threading.Event()

    def blocked(*args, **kwargs):
        entered.set()
        assert release.wait(10), "Test did not release histogram serialization"
        return original(*args, **kwargs)

    monkeypatch.setattr(selected, method, blocked)
    with ThreadPoolExecutor(max_workers=2) as pool:
        draining = pool.submit(stats.drain_all)
        try:
            assert entered.wait(5), "Reporter did not reach histogram serialization"
            # This must finish while the old window is still blocked, not merely
            # after serialization completes and releases the old recording lock.
            writing = pool.submit(record_window, stats, True)
            writing.result(timeout=2)
            assert not draining.done()
        finally:
            release.set()
        assert draining.result(timeout=5) == expected_first
    assert stats.drain_all() == expected_second
    assert stats.drain_all() == ([], [])
    assert stats.first_ms_snapshot() == {"ReadItem": [10, 60_004], "WriteItem": [2, 2]}
    assert stats.drain_loop_lag() == 12
    assert stats.schedule_snapshot() == [{"launched": 1}]


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -1])
@pytest.mark.parametrize("method", ["record", "record_ru", "record_server_ms"])
def test_stats_reject_invalid_measurements(modules, method, value):
    with pytest.raises(ValueError):
        getattr(modules["perf_stats"].Stats(), method)("ReadItem", value)


def test_latency_ignores_error_completion_and_cleanup_rows(modules):
    row = measurement(modules)
    error = {"record_type": "error", "workload_id": row["workload_id"], "error_message": "failed"}
    cleanup = measurement(modules, operation="CreateItemCleanUpFailure", count=0, errors=1, hist_b64=None)
    cells, provenance = modules["latency_report"]._aggregate(
        Rows([row, error, completion(row), cleanup]), "baseline-", STAMP)
    cell = cells[("read", "driver")]
    assert cell["count"] == 2 and cell["errors"] == 0
    assert cell["window_s"] == 60 and cell["hist"].total_count == 2
    assert provenance == (["a" * 40], 0, 1)


def test_missing_histogram_is_not_a_fast_p99(modules):
    row = measurement(modules, hist_b64=None)
    cells, _ = modules["latency_report"]._aggregate(Rows([row]), "baseline-", STAMP)
    assert math.isnan(modules["latency_report"]._pctile_ms(cells[("read", "driver")], 99))


def test_wrong_histogram_sample_count_fails(modules):
    with pytest.raises(ValueError, match="samples"):
        modules["latency_report"]._aggregate(Rows([measurement(modules, count=99)]), "baseline-", STAMP)


def test_missing_retry_evidence_cannot_cancel_positive_counts(modules):
    row = measurement(modules, retry_calls=-1)
    next_row = measurement(modules, retry_calls=1, interval_id="process-1-2", elapsed_seconds=120)
    cells, _ = modules["latency_report"]._aggregate(Rows([row, next_row]), "baseline-", STAMP)
    assert cells[("read", "driver")]["retry_calls"] is None


def test_ru_average_uses_header_sample_counts_not_success_counts(modules):
    rows = [
        measurement(modules, ru_sum=10, ru_count=1, mean_ru=10),
        measurement(modules, ru_sum=6, ru_count=2, mean_ru=3),
    ]
    cells, _ = modules["latency_report"]._aggregate(Rows(rows), "baseline-", STAMP)
    assert cells[("read", "driver")]["ru_weighted"] == 16
    assert cells[("read", "driver")]["ru_count"] == 3


def test_latency_labels_explain_counter_and_charge_coverage(modules):
    row = measurement(modules, ru_sum=2, ru_count=1)
    report = modules["latency_report"]
    cells, _ = report._aggregate(Rows([row]), "baseline-", STAMP)
    text = report._fmt_cell("read", "driver", cells[("read", "driver")])
    assert "RU/sample=" in text and "ru_samples=1" in text
    assert "terminal_429=" in text and "recorded_non_initial=" in text
    assert "RU/op=" not in text and "retries=" not in text


def test_mixed_throughput_counts_shared_window_once(modules):
    read = measurement(modules, workload_id=f"mixed-blend-driver-{STAMP}")
    create = {**read, "operation": "CreateItem"}
    per_op, blended, _ = modules["mixed_report"]._aggregate(Rows([read, create]), "mixed-", STAMP)
    assert blended["driver"]["count"] == 4
    assert blended["driver"]["window_s"] == 60
    assert len(per_op) == 2


def test_mixed_rare_operation_uses_entire_run_for_rate_only(modules):
    report = modules["mixed_report"]
    read = measurement(modules, workload_id=f"mixed-blend-driver-{STAMP}", interval_duration_seconds=10)
    later = {**read, "interval_id": "process-1-2", "interval_number": 2, "elapsed_seconds": 70}
    stats = modules["perf_stats"].Stats()
    stats.record("PatchItem", 7)
    patch = {**read, **stats.drain_all()[0][0]}
    per_op, _, _ = report._aggregate(Rows([read, patch, later]), "mixed-", STAMP)
    cell = per_op["driver", "patch"]
    assert cell["count"] / cell["window_s"] == 0.05
    assert report._pctile_ms(cell, 99) == pytest.approx(7, abs=0.01)
    assert "0.05" in report._fmt("patch", cell)


def test_zero_success_error_window_needs_no_histogram(modules):
    row = measurement(modules, count=0, errors=1, hist_b64=None)
    cells, _ = modules["latency_report"]._aggregate(Rows([row]), "baseline-", STAMP)
    assert cells[("read", "driver")]["no_hist_windows"] == 0
    assert math.isnan(modules["latency_report"]._pctile_ms(cells[("read", "driver")], 99))


def test_cold_samples_deduplicate_process_windows(modules):
    row = measurement(modules, workload_id=f"cold-read-driver-{STAMP}",
                      cold_first_ms=20, cold_first_n_ms=[20, 5])
    later = {**row, "interval_id": "process-1-2", "cold_first_n_ms": [20, 5, 2]}
    cells, _, _ = modules["coldstart_report"]._aggregate(Rows([row, later]), "cold-", STAMP)
    assert cells[("driver", "read")] == {"firsts": [20], "curves": [[20, 5, 2]]}


def test_cold_first_success_does_not_hide_failed_first_call(modules):
    row = measurement(modules, workload_id=f"cold-read-driver-{STAMP}", errors=1, cold_first_ms=20)
    with pytest.raises(ValueError, match="first success"):
        modules["coldstart_report"]._aggregate(Rows([row]), "cold-", STAMP)


def test_nearest_rank_percentile(modules):
    assert modules["coldstart_report"]._pct(list(range(1, 11)), 50) == 5


@pytest.mark.parametrize("value", ["unknown", "", "branch-main", "none", "xyz12345"])
def test_invalid_commit_labels_fail_every_report_gate(modules, value):
    assert not modules["perf_driver_commit_gate"].decide([value], 0, 1)[0]


@pytest.mark.parametrize("labels, counted", [
    ({"config_backend": "driver"}, True),
    ({"config_backend": "driver-large"}, True),
    ({"runtime_backend": "ItemOperationClient"}, True),
    ({"config_backend": "other", "runtime_backend": "ItemOperationClient"}, False),
    ({"runtime_backend": "UnexpectedClient"}, False),
])
def test_commit_gate_finds_driver_rows_by_label_or_runtime_client(modules, labels, counted):
    gate = modules["perf_driver_commit_gate"]
    assert gate.is_driver_row(labels) is counted
    ok, _ = gate.evaluate([{**labels, "driver_commit": "unknown"}])
    assert ok is not counted


def test_partial_unknown_binding_or_wrong_runtime_does_not_pass(modules):
    first = measurement(modules)
    unknown = measurement(modules, binding_calls=-1, elapsed_seconds=120, interval_id="process-1-2")
    validator = modules["perf_validate"]
    assert not validator.check_backend_execution(Rows([first, unknown]), "baseline-", STAMP)[0]
    wrong = measurement(modules, runtime_backend="UnexpectedClient")
    assert not validator.check_backend_execution(Rows([wrong]), "baseline-", STAMP)[0]


@pytest.mark.parametrize("kinds, accepted", [
    (["customer", "customer"], True),
    (["customer", None], False),
    (["customer", "probe"], False),
    ([None, None], False),
])
def test_customer_build_cell_is_scored_on_python_counts_only_when_every_row_says_so(modules, kinds, accepted):
    rows = [measurement(modules, binding_calls=-1, attempt_calls=-1, retry_calls=-1,
                        binding_build_kind=kind, elapsed_seconds=60.0 * (i + 1),
                        interval_id=f"process-1-{i + 1}", interval_number=i + 1)
            for i, kind in enumerate(kinds)]
    ok, lines = modules["perf_validate"].check_backend_execution(Rows(rows), "baseline-", STAMP)
    assert ok is accepted
    if accepted:
        assert any("execute_calls(customer build)=" in line for line in lines)


@pytest.mark.parametrize("fetches, accepted", [(3, True), (0, False)])
def test_customer_build_query_cell_still_needs_page_fetches(modules, fetches, accepted):
    row = measurement(
        modules, operation="QueryItems", count=100, duration_kind="whole_query",
        query_measurement={"scenario": "aggregate"}, execute_calls=0,
        page_fetches=fetches, binding_calls=-1, binding_build_kind="customer",
    )
    assert modules["perf_validate"].check_backend_execution(Rows([row]), "", "")[0] is accepted


def test_reporter_records_carry_the_backend_and_pass_the_validator(modules, monkeypatch):
    module = modules["perf_reporter"]
    counters = module.backend_counters
    backend, kind = "driver", "customer"
    monkeypatch.setattr(counters, "binding_build_kind", lambda: kind)
    for name in ("binding_operation_count", "binding_attempt_count", "binding_retry_count"):
        monkeypatch.setattr(counters, name, lambda: None)
    monkeypatch.setattr(counters, "runtime_backend", lambda: "ItemOperationClient")
    executes = [0]
    monkeypatch.setattr(counters, "execute_count", lambda: executes[0])
    stats = modules["perf_stats"].Stats()
    reporter = module.PerfReporter(stats, {
        "report_interval": 60, "workload_id": f"baseline-read-{backend}-{STAMP}",
        "commit_sha": "x", "driver_commit": "a" * 40})
    reporter._container = Rows()
    stats.record("ReadItem", 1)
    stats.record_error("ReadItem", "failed", "")
    executes[0] = 1
    reporter.stop()
    records = reporter._container.rows
    assert sorted({row["record_type"] for row in records}) == ["completion", "error", "measurement"]
    assert {(row["config_backend"], row["binding_build_kind"]) for row in records} == {(backend, kind)}
    ok, lines = modules["perf_validate"].check_backend_execution(Rows(records), "baseline-", STAMP)
    assert ok, lines


def _report_exit(modules, monkeypatch, capsys, rows, *argv):
    report = modules["latency_report"]
    monkeypatch.setattr(report, "_connect", lambda: Rows(rows))
    monkeypatch.setattr(sys, "argv", ["latency_report", "--run-id", STAMP, *argv])
    with pytest.raises(SystemExit) as result:
        report.main()
    return result.value.code, capsys.readouterr().out


@pytest.mark.parametrize("check", ["--workload-health", "--fixed-rate-gate", "--point-read-gate"])
@pytest.mark.parametrize("kind, retries, strict, expected_exit", [
    ("customer", -1, False, 0),  # no counter by design: labeled unverified, not failed
    ("customer", -1, True, 1),   # strict proof requested
    ("probe", -1, False, 1),     # a probe build must have the counter
    ("probe", 0, False, 0),
    ("probe", 2, False, 1),      # retries observed
])
def test_retry_evidence_separates_unverified_from_observed(
        modules, monkeypatch, capsys, check, kind, retries, strict, expected_exit):
    row = fixed_rate_row(modules, delay_ms=1, sdk_ms=1, binding_build_kind=kind,
                         binding_calls=-1 if retries < 0 else 2, attempt_calls=-1 if retries < 0 else 2 + retries,
                         retry_calls=retries)
    rows = [row, completion(row, fixed_rate_schedules=[schedule_record()])]
    argv = [check] + (["--require-retry-counter"] if strict else [])
    code, output = _report_exit(modules, monkeypatch, capsys, rows, *argv)
    assert code == expected_exit, output
    unverified = kind == "customer" and not strict
    assert ("recorded_non_initial=unverified" in output) is (kind == "customer")
    assert ("### RETRIES UNVERIFIED (customer build, no retry counter): read driver ###" in output) is unverified
    if check != "--workload-health":
        assert ("[unverified] read driver: customer build has no retry counter" in output) is unverified
        assert ("recorded non-initial requests = 0" in output) is not unverified
    assert "build=" + kind in output


@pytest.mark.parametrize("field", ["binding_calls", "attempt_calls", "retry_calls"])
@pytest.mark.parametrize("value", [0, 1])
def test_customer_rows_that_record_native_counters_are_refused(modules, field, value):
    customer = {"binding_calls": -1, "attempt_calls": -1, "retry_calls": -1, "binding_build_kind": "customer"}
    good = measurement(modules, **customer)
    bad = {**good, field: value, "interval_id": "process-1-2", "interval_number": 2, "elapsed_seconds": 120}
    with pytest.raises(ValueError, match="labeled as a customer build but records native counters"):
        modules["latency_report"]._aggregate(Rows([good, bad]), "baseline-", STAMP)


def test_recorded_retry_is_not_hidden_by_a_window_without_the_counter(modules):
    first = fixed_rate_row(modules, delay_ms=1, sdk_ms=1, binding_build_kind="probe",
                           binding_calls=-1, attempt_calls=-1, retry_calls=-1)
    second = {**first, "binding_calls": 2, "attempt_calls": 3, "retry_calls": 1,
              "interval_id": "process-1-2", "interval_number": 2, "elapsed_seconds": 120}
    cell = modules["latency_report"]._aggregate(Rows([first, second]), "baseline-", STAMP)[0][("read", "driver")]
    assert modules["latency_report"]._retry_evidence(cell) == "observed"
    assert "recorded_non_initial=>=1(some windows missing)" in modules["latency_report"]._fmt_cell("read", "driver", cell)


@pytest.mark.parametrize("name", ["latency_report", "client_service_duration_report", "mixed_report", "coldstart_report"])
def test_reports_refuse_to_pool_rows_from_different_builds(modules, name):
    prefix = "mixed-" if name == "mixed_report" else "baseline-"
    first = measurement(modules, workload_id=f"{prefix}read-driver-{STAMP}", binding_build_kind="probe")
    second = {**first, "binding_build_kind": "customer", "interval_id": "process-1-2",
              "interval_number": 2, "elapsed_seconds": 120,
              "binding_calls": -1, "attempt_calls": -1, "retry_calls": -1}
    with pytest.raises(ValueError, match="different binding builds"):
        modules[name]._aggregate(Rows([first, second]), prefix, STAMP)
    unlabeled = {k: v for k, v in first.items() if k != "binding_build_kind"}
    with pytest.raises(ValueError, match="does not record binding_build_kind"):
        modules[name]._aggregate(Rows([unlabeled]), prefix, STAMP)


def _harness_calls(name):
    import ast

    for path in sorted(WORKLOADS.glob("*.py")):
        if path.name.startswith("test_"):
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call):
                func = node.func
                called = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", None)
                if called == name:
                    yield path.name, node


def _splat_keywords(path, node):
    """Keyword names a call writes out.

    ** mappings are built at run time and are not followed here; the shared
    per-call one (workload_utils._extra_kwargs) is checked in the query test.
    """
    return [keyword.arg for keyword in node.keywords if keyword.arg is not None]


def test_harness_query_calls_bind_to_real_v5_query_items(modules, monkeypatch):
    import ast
    import inspect
    from azure.cosmos import ContainerProxy
    from azure.cosmos.aio import ContainerProxy as AsyncContainerProxy

    monkeypatch.setattr(modules["workload_utils"], "REQUEST_TIMEOUT", 30)
    shared = list(modules["workload_utils"]._extra_kwargs(["East US"]))
    assert shared == ["excluded_locations", "timeout"]
    # Method calls only: workload_utils also defines a harness function named query_items.
    calls = [(path, node) for path, node in _harness_calls("query_items")
             if isinstance(node.func, ast.Attribute)]
    assert len(calls) > 20
    for path, node in calls:
        names = _splat_keywords(path, node) + shared
        positional = [object()] * len(node.args)
        for entry in (ContainerProxy.query_items, AsyncContainerProxy.query_items):
            try:
                # bind_partial: some calls pass the query itself in a run-time mapping.
                inspect.signature(entry).bind_partial(None, *positional, **dict.fromkeys(names))
            except TypeError as exc:
                pytest.fail(f"{path}:{node.lineno} {entry.__module__}: {exc}")


def _client_constructor_calls():
    """Yield (file, call, client class) for every call to a CosmosClient name a file imports.

    Files import the client under their own names (workload.py uses AsyncClient and
    SyncClient), so each name is resolved from that file's own import lines.
    """
    import ast
    from azure.cosmos import CosmosClient
    from azure.cosmos.aio import CosmosClient as AsyncCosmosClient

    classes = {"azure.cosmos": CosmosClient, "azure.cosmos.aio": AsyncCosmosClient}
    for path in sorted(WORKLOADS.glob("*.py")):
        if path.name.startswith("test_"):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = {
            alias.asname or alias.name: classes[node.module]
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module in classes
            for alias in node.names if alias.name == "CosmosClient"
        }
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) in names:
                yield path.name, node, names[node.func.id]


def test_harness_client_calls_bind_to_real_v5_cosmos_client(modules):
    import ast
    import inspect

    calls = list(_client_constructor_calls())
    called = {(path, node.func.id) for path, node, _ in calls}
    # The workload's own clients are made through aliases; the scan must see them.
    assert {("workload.py", "AsyncClient"), ("workload.py", "SyncClient")} <= called
    for path, node, client in calls:
        names = [k.arg for k in node.keywords if k.arg is not None]
        positional = [object()] * len([a for a in node.args if not isinstance(a, ast.Starred)])
        try:
            inspect.signature(client.__init__).bind(None, *positional, **dict.fromkeys(names))
        except TypeError as exc:
            pytest.fail(f"{path}:{node.lineno} {client.__module__}: {exc}")


@pytest.mark.parametrize("name, accepted", [
    ("ItemOperationClient", True), ("UnexpectedClient", False),
])
def test_only_the_item_operation_client_runtime_is_accepted(modules, name, accepted):
    row = measurement(modules, runtime_backend=name)
    assert modules["perf_validate"].check_backend_execution(Rows([row]), "baseline-", STAMP)[0] is accepted


def test_unknown_backend_label_is_refused(modules):
    row = measurement(modules, config_backend="other")
    assert not modules["perf_validate"].check_backend_execution(Rows([row]), "baseline-", STAMP)[0]


def test_profiler_reads_private_process_counters(modules):
    counters = importlib.import_module("perf_backend_counters")
    from azure.cosmos import _rust as binding
    for kind in ("operation", "attempt", "retry"):
        probe = getattr(binding, f"_debug_{kind}_count", None)
        expected = probe() if probe is not None else None
        assert getattr(counters, f"binding_{kind}_count")() == expected


def test_final_missing_window_and_entire_cell_fail(modules):
    row = measurement(modules)
    validator = modules["perf_validate"]
    assert validator.check_completion(Rows([row, completion(row)]), "baseline-", STAMP)[0]
    assert not validator.check_completion(Rows([row]), "baseline-", STAMP)[0]
    assert not validator.check_completion(
        Rows([row, completion(row, interval_count=2, summary_count=2, total_count=4)]),
        "baseline-", STAMP)[0]
    assert not validator.check_completion(
        Rows([row, completion(row)]), "baseline-", STAMP,
        [row["workload_id"], f"baseline-create-driver-{STAMP}"])[0]


def test_empty_data_does_not_pass_quality_or_backend_gate(modules):
    rows = Rows([{"record_type": "completion"}])
    assert not modules["perf_validate"].check_quality(rows, "", "")[0]
    assert not modules["perf_validate"].check_backend_execution(rows, "", "")[0]


def test_reporter_failure_warning_detected(modules, tmp_path):
    (tmp_path / "cell.log").write_text("PerfReporter final flush failed: network error\n")
    assert not modules["perf_validate"].check_warnings(str(tmp_path))[0]


def test_mixed_continuity_deduplicates_windows(modules):
    row = measurement(modules)
    other = {**row, "operation": "CreateItem"}
    ok, lines = modules["perf_validate"].check_continuity(Rows([row, other]), "baseline-", STAMP, 60)
    assert ok and "rows=1" in lines[0]


def test_reporter_emits_fractional_timeout_and_completion(modules, monkeypatch):
    monkeypatch.setenv("COSMOS_REQUEST_TIMEOUT", "1.5")
    stats = modules["perf_stats"].Stats()
    config = {"report_interval": 60, "workload_id": f"baseline-read-driver-{STAMP}",
              "commit_sha": "b" * 40, "driver_commit": "a" * 40}
    reporter = modules["perf_reporter"].PerfReporter(stats, config)
    reporter._container = Rows()
    stats.record("ReadItem", 1)
    reporter.stop()
    row, final = reporter._container.rows
    assert row["config_request_timeout"] == 1.5
    assert final["record_type"] == "completion" and final["total_count"] == 1
    assert row["process_id"] == final["process_id"]


def test_reporter_failed_write_fails_stop(modules):
    class Broken(Rows):
        def upsert_item(self, row):
            raise OSError("sink unavailable")
    stats = modules["perf_stats"].Stats()
    reporter = modules["perf_reporter"].PerfReporter(
        stats, {"report_interval": 60, "workload_id": "test", "commit_sha": "x", "driver_commit": "y"})
    reporter._container = Broken()
    stats.record("ReadItem", 1)
    with pytest.raises(RuntimeError, match="incomplete"):
        reporter.stop()


def test_failed_sampling_cannot_be_reported_as_zero_memory(modules, monkeypatch):
    reporter_module = modules["perf_reporter"]
    stats = modules["perf_stats"].Stats()
    reporter = reporter_module.PerfReporter(
        stats, {"report_interval": 60, "workload_id": "test", "commit_sha": "x", "driver_commit": "y"})
    reporter._container = Rows()
    def unavailable():
        raise OSError("memory sampling unavailable")
    monkeypatch.setattr(reporter._process, "memory_info", unavailable)
    stats.record("ReadItem", 1)
    with pytest.raises(RuntimeError, match="incomplete"):
        reporter.stop()
    assert reporter._container.rows == []


def test_reporter_startup_failure_is_sticky(modules, monkeypatch):
    module = modules["perf_reporter"]
    reporter = module.PerfReporter(modules["perf_stats"].Stats(), {})
    monkeypatch.setattr(module, "_get_cpu_percent", lambda process: (_ for _ in ()).throw(OSError("denied")))
    reporter._run()
    assert isinstance(reporter._failure, OSError)


def test_mixed_quality_does_not_hide_a_failing_operation(modules):
    good = measurement(modules)
    failed = {**good, "operation": "CreateItem", "count": 0, "errors": 1, "hist_b64": None}
    assert not modules["perf_validate"].check_quality(Rows([good, failed]), "baseline-", STAMP)[0]


def test_fractional_counts_are_rejected(modules):
    with pytest.raises(ValueError, match="integers"):
        list(modules["perf_results"].summary_rows([measurement(modules, count=1.5)]))


@pytest.mark.parametrize("name", ["latency_report", "mixed_report", "coldstart_report",
                                 "scale_verdict", "scaleout_report", "leak_verdict"])
def test_report_cli_rejects_no_measurements(modules, monkeypatch, name):
    module = importlib.import_module(name)
    monkeypatch.setattr(module, "_connect", lambda: Rows([{"record_type": "completion"}]))
    monkeypatch.setattr(sys, "argv", [name, "--prefix", "test-", "--stamp", STAMP])
    with pytest.raises(SystemExit) as result:
        module.main()
    assert result.value.code != 0


@pytest.mark.parametrize("value", ["nan", "inf", "-1"])
@pytest.mark.parametrize("flag", ["--expected-rps", "--max-p99-ms"])
def test_latency_cli_rejects_invalid_threshold_before_connecting(modules, monkeypatch, value, flag):
    module = modules["latency_report"]
    monkeypatch.setattr(module, "_connect", lambda: pytest.fail("Invalid threshold reached the results account"))
    monkeypatch.setattr(sys, "argv", ["latency_report", flag, value])
    with pytest.raises(SystemExit) as result:
        module.main()
    assert result.value.code == 2


def test_fractional_mix_is_sampled_without_rounding_rare_operation_away(modules, monkeypatch):
    utils = modules["workload_utils"]
    def choose(operations, weights, k):
        assert operations == ["read", "patch"] and weights == [99.5, 0.5] and k == 1
        return ["patch"]
    monkeypatch.setattr(utils.random, "choices", choose)
    assert utils._mix_counts({"read": 99.5, "patch": 0.5}, 1) == {"patch": 1}


def test_fixed_rate_instrumentation_failure_propagates(modules):
    utils = modules["workload_utils"]
    class BrokenStats(modules["perf_stats"].Stats):
        def record(self, *args, **kwargs):
            raise ValueError("cannot record latency")
        def record_error(self, *args, **kwargs):
            raise ValueError("cannot record errors")
    async def run():
        stop = asyncio.Event()
        class Container:
            async def read_item(self, *args, **kwargs):
                return {}
        await utils.run_fixed_rate(Container(), [], BrokenStats(), ["read"], 1000, 1, stop)
    with pytest.raises(RuntimeError, match="instrumentation"):
        asyncio.run(run())


def test_mixed_unknown_throttles_remain_unknown(modules):
    row = measurement(modules, workload_id=f"mixed-blend-driver-{STAMP}")
    del row["throttled_429"]
    _, blended, _ = modules["mixed_report"]._aggregate(Rows([row]), "mixed-", STAMP)
    assert blended["driver"]["throttled_429"] is None


def test_cargo_build_details_use_resolved_git_revision(modules, monkeypatch):
    build_details = importlib.import_module("perf_build_details")
    def metadata(command, **kwargs):
        assert command == ["cargo", "metadata", "--locked", "--offline", "--format-version", "1"]
        return json.dumps({"packages": [{
            "name": "azure_data_cosmos_driver",
            "source": "git+https://example.invalid/driver?rev=short#" + "a" * 40,
        }]})
    monkeypatch.setattr(build_details.subprocess, "check_output", metadata)
    assert build_details.driver_commit() == "a" * 40


@pytest.mark.parametrize("vcs_info, expected", [
    ({"git": {"sha1": "c" * 40}, "path_in_vcs": "sdk/cosmos/azure_data_cosmos_driver"}, "c" * 40),
    ({"path_in_vcs": "sdk/cosmos/azure_data_cosmos_driver"}, None),
])
def test_cargo_build_details_read_registry_driver_commit(modules, monkeypatch, tmp_path, vcs_info, expected):
    build_details = importlib.import_module("perf_build_details")
    (tmp_path / ".cargo_vcs_info.json").write_text(json.dumps(vcs_info))
    monkeypatch.setattr(build_details.subprocess, "check_output", lambda *args, **kwargs: json.dumps({"packages": [{
        "name": "azure_data_cosmos_driver",
        "source": "registry+https://github.com/rust-lang/crates.io-index",
        "manifest_path": str(tmp_path / "Cargo.toml"),
    }]}))
    if expected:
        assert build_details.driver_commit() == expected
    else:
        with pytest.raises(ValueError, match="cargo_vcs_info"):
            build_details.driver_commit()


@pytest.mark.parametrize("module, expected", [
    ({"__driver_version__": "azure_data_cosmos_driver@1.2.3"}, "c" * 40),
    ({"__driver_version__": "azure_data_cosmos_driver@9.9.9"}, "azure_data_cosmos_driver@9.9.9"),
    ({"__driver_version__": "unknown"}, "unknown"),
    ({}, "unknown"),
])
def test_extension_driver_commit_maps_v5_release_label_to_locked_commit(
        modules, monkeypatch, tmp_path, module, expected):
    # The binding layer embeds only the crates.io release; the commit comes from the locked crate.
    from types import SimpleNamespace

    build_details = importlib.import_module("perf_build_details")
    (tmp_path / ".cargo_vcs_info.json").write_text(json.dumps({"git": {"sha1": "c" * 40}}))
    monkeypatch.setattr(build_details.subprocess, "check_output", lambda *args, **kwargs: json.dumps({"packages": [{
        "name": "azure_data_cosmos_driver", "version": "1.2.3",
        "source": "registry+https://github.com/rust-lang/crates.io-index",
        "manifest_path": str(tmp_path / "Cargo.toml"),
    }]}))
    assert build_details.extension_driver_commit(SimpleNamespace(**module)) == expected


@pytest.mark.parametrize("source", [None, "path+local", "git+url#short"])
def test_cargo_build_details_reject_unidentified_source(modules, monkeypatch, source):
    build_details = importlib.import_module("perf_build_details")
    monkeypatch.setattr(build_details.subprocess, "check_output", lambda *args, **kwargs:
                        json.dumps({"packages": [{"name": "azure_data_cosmos_driver", "source": source}]}))
    with pytest.raises(ValueError, match="locked Git or registry"):
        build_details.driver_commit()


@pytest.mark.parametrize("relative_path", [
    "azure/cosmos/client.py",
    "tests/workloads/profiling_config.env.template",
    "tests/workloads/workload_config_helpers.py",
])
def test_source_fingerprint_catches_uncommitted_edits(modules, monkeypatch, tmp_path, relative_path):
    build_details = importlib.import_module("perf_build_details")
    monkeypatch.setattr(build_details, "PACKAGE_ROOT", tmp_path)
    source = tmp_path / relative_path
    source.parent.mkdir(parents=True)
    source.write_text("value = 1\n")
    before = build_details.source_digest()
    assert before == build_details.source_digest()
    source.write_text("value = 2\n")
    assert build_details.source_digest() != before


def test_source_fingerprint_ignores_workload_unit_tests(modules, monkeypatch, tmp_path):
    """Editing a unit test next to the performance tools does not change the fingerprint,
    so it does not end a profiling session.
    """
    build_details = importlib.import_module("perf_build_details")
    monkeypatch.setattr(build_details, "PACKAGE_ROOT", tmp_path)
    workloads = tmp_path / "tests" / "workloads"
    workloads.mkdir(parents=True)
    (workloads / "workload.py").write_text("value = 1\n")
    unit_test = workloads / "test_workload_unit.py"
    unit_test.write_text("value = 1\n")
    before = build_details.source_digest()
    unit_test.write_text("value = 2\n")
    assert build_details.source_digest() == before


@pytest.mark.parametrize("profiling_session_id", [None, STAMP, "20260918-120000000"])
def test_manifest_escapes_values_and_excludes_credentials(modules, monkeypatch, tmp_path, profiling_session_id):
    manifest = importlib.import_module("perf_manifest")
    monkeypatch.setenv("AZURE_COSMOS_ASYNC_COMPLETION_QUEUE_ENABLED", "0")
    monkeypatch.setattr(manifest, "driver_commit", lambda: "a" * 40)
    monkeypatch.setattr(manifest, "source_digest", lambda: "b" * 64)
    monkeypatch.setattr(manifest, "extension_details", lambda: {"binding_sha256": "c" * 64})
    monkeypatch.setattr(manifest.subprocess, "check_output", lambda *args, **kwargs: 'value "with quotes"')
    monkeypatch.setenv("COSMOS_DATABASE", 'db"quoted')
    monkeypatch.setenv("COSMOS_KEY", "synthetic-key-must-not-be-written")
    monkeypatch.setenv("RESULTS_COSMOS_KEY", "synthetic-results-key-must-not-be-written")
    monkeypatch.setenv("PROFILING_CONFIG_PATH", "/home/test/profiling_config.env")
    monkeypatch.setenv("PROFILING_CONFIG_SHA256", "d" * 64)
    monkeypatch.delenv("PROFILING_SESSION_ID", raising=False)
    if profiling_session_id:
        monkeypatch.setenv("PROFILING_SESSION_ID", profiling_session_id)
    manifest.write_manifest(tmp_path, STAMP, "test")
    text = (tmp_path / f"manifest-{STAMP}.json").read_text()
    assert json.loads(text)["account"]["database"] == 'db"quoted'
    record = json.loads(text)
    assert record["stamp"] == STAMP
    assert record["queue_requested"] == "disabled" and record["queue_actual"] == "pending"
    assert record["build"]["python_executable"] == sys.executable
    assert record["build"]["python_environment"] == sys.prefix
    assert record.get("profiling_session_id") == profiling_session_id
    assert ("profiling_session_id" in record) == (profiling_session_id is not None)
    assert record["configuration"] == {
        "path": "/home/test/profiling_config.env", "sha256": "d" * 64,
    }
    assert "synthetic-key" not in text and "synthetic-results-key" not in text


@pytest.mark.parametrize("flag,path,requested,actual", [
    (None, "queue", "default", "queue"),
    ("true", "queue", "enabled", "queue"),
    (" FALSE ", "bridge", "disabled", "disabled"),
    ("0", "bridge", "disabled", "disabled"),
    (None, "bridge", "default", "fallback"),
    ("1", "bridge", "enabled", "fallback"),
])
def test_queue_mode_from_binding_reaches_rows_and_manifest(modules, monkeypatch, tmp_path,
                                                          flag, path, requested, actual):
    import azure.cosmos as sdk
    name = "AZURE_COSMOS_ASYNC_COMPLETION_QUEUE_ENABLED"
    monkeypatch.delenv(name, raising=False)
    if flag is not None:
        monkeypatch.setenv(name, flag)
    monkeypatch.setenv("WORKLOAD_USE_SYNC", "false")
    monkeypatch.setattr(sdk._rust, "_async_completion_path", lambda: path, raising=False)
    stats = modules["perf_stats"].Stats()
    reporter = modules["perf_reporter"].PerfReporter(stats, {
        "report_interval": 60, "workload_id": f"baseline-read-driver-{STAMP}",
        "commit_sha": "b" * 40, "driver_commit": "a" * 40,
    })
    reporter._container = Rows()
    stats.record("ReadItem", 1)
    reporter.stop()
    row, done = reporter._container.rows
    assert row["queue_requested"] == done["queue_requested"] == requested
    assert row["queue_actual"] == done["queue_actual"] == actual
    manifest = tmp_path / f"manifest-{STAMP}.json"
    manifest.write_text(json.dumps({"stamp": STAMP, "queue_requested": requested, "queue_actual": "pending"}))
    ok, lines = modules["perf_validate"].check_quality(reporter._container, "baseline-", STAMP, tmp_path)
    assert ok, lines
    assert json.loads(manifest.read_text())["queue_actual"] == actual


@pytest.mark.parametrize("other", [
    {"queue_requested": "default", "queue_actual": "fallback"},
    {"queue_requested": "disabled", "queue_actual": "disabled"},
    {"queue_requested": "default", "queue_actual": "mixed"},
    {},
])
def test_reports_refuse_unlike_completion_paths(modules, other):
    first = measurement(modules, queue_requested="default", queue_actual="queue")
    second = measurement(modules, interval_id="process-1-2", interval_number=2, elapsed_seconds=120, **other)
    with pytest.raises(ValueError, match="completion mode"):
        modules["latency_report"]._aggregate(Rows([first, second]), "baseline-", STAMP)


@pytest.mark.parametrize("requested,actual", [
    ("enabled", "unknown"), ("enabled", "unobserved"), ("disabled", "disabled"), ("enabled", "mixed"),
])
def test_manifest_does_not_guess_or_override_completion_mode(modules, tmp_path, requested, actual):
    manifest = tmp_path / f"manifest-{STAMP}.json"
    original = {"stamp": STAMP, "queue_requested": "enabled", "queue_actual": "pending"}
    manifest.write_text(json.dumps(original))
    row = measurement(modules, queue_requested=requested, queue_actual=actual)
    ok, _ = modules["perf_validate"].check_quality(Rows([row]), "baseline-", STAMP, tmp_path)
    assert not ok
    assert json.loads(manifest.read_text()) == original


@pytest.mark.parametrize("memory", [None, 0, -1, float("nan"), float("inf")])
def test_leak_report_rejects_unavailable_memory(modules, monkeypatch, memory):
    module = importlib.import_module("leak_verdict")
    row = measurement(modules, workload_id=f"leak-read-driver-{STAMP}", memory_bytes=memory)
    monkeypatch.setattr(module, "_connect", lambda: Rows([row]))
    monkeypatch.setattr(sys, "argv", ["leak_verdict", "--stamp", STAMP])
    with pytest.raises(ValueError, match="RSS"):
        module.main()


def bash_executable():
    git_bash = Path(r"C:\Program Files\Git\bin\bash.exe")
    bash = str(git_bash) if os.name == "nt" and git_bash.is_file() else shutil.which("bash")
    if not bash:
        pytest.skip("Bash is required for offline launcher checks")
    return bash


def fake_profiling_environment(tmp_path, name="venvs/perfdrill"):
    activate = tmp_path / name / "bin" / "activate"
    activate.parent.mkdir(parents=True)
    activate.write_text(
        'export VIRTUAL_ENV="$(cd -- "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"\n'
        'export PATH="$VIRTUAL_ENV/bin:$PATH"\n',
        encoding="utf-8",
    )
    interpreter = activate.with_name("python3")
    interpreter.write_text(
        '#!/usr/bin/env bash\nexec "$PROFILING_TEST_PYTHON" "$@"\n', encoding="utf-8",
    )
    interpreter.chmod(0o755)
    return activate


def embedded_python(script, index=0):
    heredoc = (WORKLOADS / script).read_text(encoding="utf-8").split("<<'PY'")[index + 1]
    return heredoc.split("\n", 1)[1].split("\nPY", 1)[0]


@pytest.mark.parametrize("selection", ["default", "candidate"])
def test_profiling_environment_selection_survives_child_processes(tmp_path, selection):
    shutil.copyfile(WORKLOADS / "profiling_common.sh", tmp_path / "profiling_common.sh")
    for name in ("venvs/perfdrill", "candidate environment"):
        fake_profiling_environment(tmp_path, name)
    selected = "venvs/perfdrill" if selection == "default" else "candidate environment"
    command = (
        'export HOME="$PWD"\nunset PROFILING_VENV\n'
        'export VIRTUAL_ENV="$HOME/unrelated-active-environment"\n'
        'source ./profiling_common.sh\n'
    )
    if selection == "candidate":
        command += 'PROFILING_VENV="$PWD/candidate environment"\n'
    command += (
        'profiling_activate_python || exit $?\n'
        f'[[ "$VIRTUAL_ENV" -ef "$PWD/{selected}" ]] || exit 3\n'
        '[[ "$PROFILING_VENV" == "$VIRTUAL_ENV" ]] || exit 4\n'
        "bash --noprofile --norc -c 'source ./profiling_common.sh; "
        'profiling_activate_python || exit $?; '
        f'[[ "$VIRTUAL_ENV" -ef "$PWD/{selected}" ]]\'\n'
    )
    result = subprocess.run([bash_executable(), "-c", command], cwd=tmp_path,
                            capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("defect", [
    "empty", "relative", "missing", "interpreter", "failed", "wrong", "unset", "wrong_path",
])
def test_profiling_environment_selection_fails_without_falling_back(tmp_path, defect):
    shutil.copyfile(WORKLOADS / "profiling_common.sh", tmp_path / "profiling_common.sh")
    activate = fake_profiling_environment(tmp_path, "candidate")
    scripts = {
        "failed": "return 1\n",
        "wrong": 'export VIRTUAL_ENV="$HOME"\n',
        "unset": "unset VIRTUAL_ENV\n",
        "wrong_path": 'export VIRTUAL_ENV="$HOME/candidate"\n',
    }
    if defect in scripts:
        activate.write_text(scripts[defect], encoding="utf-8")
    elif defect == "missing":
        activate.unlink()
    elif defect == "interpreter":
        activate.with_name("python3").unlink()
    selected = {"empty": '""', "relative": '"candidate"'}.get(defect, '"$PWD/candidate"')
    command = (
        'export HOME="$PWD"\nsource ./profiling_common.sh\n'
        'export VIRTUAL_ENV="$HOME/previous-environment"\n'
        f'PROFILING_VENV={selected}\nprofiling_activate_python\n'
    )
    result = subprocess.run([bash_executable(), "-c", command], cwd=tmp_path,
                            capture_output=True, text=True, timeout=15)
    assert result.returncode == 2, result.stdout + result.stderr
    assert "ERROR:" in result.stderr


@pytest.mark.parametrize("field", ["python_executable", "python_environment"])
@pytest.mark.parametrize("matching", [False, True])
def test_session_validation_checks_the_recorded_python_environment(
    modules, monkeypatch, tmp_path, field, matching
):
    details = importlib.import_module("perf_build_details")
    extension = {
        "binding_sha256": "a" * 64,
        "binding_python_commit": "b" * 40,
        "binding_driver_commit": "c" * 40,
    }
    current = {"python_executable": sys.executable, "python_environment": sys.prefix}
    monkeypatch.setattr(details, "extension_details", lambda: extension)
    monkeypatch.setattr(details, "source_digest", lambda: "d" * 64)
    manifest = {
        "stamp": STAMP, "phase": "read-baseline",
        "account": {"uri": "https://example.invalid", "database": "db", "container": "items"},
        "build": {"source_sha256": "d" * 64, **extension,
                  field: current[field] if matching else "different-environment"},
    }
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", [
        "-", str(path), STAMP, "read-baseline", "https://example.invalid", "db", "items",
    ])
    code = compile(embedded_python("profiling_common.sh", index=1), "session-validation", "exec")
    if matching:
        exec(code, {})
    else:
        with pytest.raises(SystemExit) as error:
            exec(code, {})
        assert error.value.code == 1


@pytest.mark.parametrize("saved_name", ["PROFILING_SESSION_ID", "missing"])
@pytest.mark.parametrize("manifest_id", [None, STAMP, "20260918-120000000"])
@pytest.mark.parametrize("configuration_hash", [None, "same", "changed"])
def test_profiling_session_identifier_restore(tmp_path, saved_name, manifest_id, configuration_hash):
    shutil.copyfile(WORKLOADS / "profiling_common.sh", tmp_path / "profiling_common.sh")
    folder = tmp_path / "session"
    folder.mkdir()
    settings = ['export PROFILING_SESSION_DIR="$PWD/session"', 'export PROFILING_SESSION_LABEL="point-read-profile"']
    if saved_name == "PROFILING_SESSION_ID":
        settings.append(f'export PROFILING_SESSION_ID="{STAMP}"')
    (folder / "session.env").write_text("\n".join(settings) + "\n", encoding="utf-8")
    extension = {
        "binding_sha256": "a" * 64,
        "binding_python_commit": "b" * 40,
        "binding_driver_commit": "c" * 40,
    }
    manifest = {
        "stamp": STAMP, "phase": "point-read-profile",
        "account": {"uri": "https://example.invalid", "database": "db", "container": "items"},
        "build": {"source_sha256": "d" * 64, **extension},
    }
    if manifest_id is not None:
        manifest["profiling_session_id"] = manifest_id
    if configuration_hash is not None:
        manifest["configuration"] = {"sha256": configuration_hash}
    (folder / f"manifest-{STAMP}.json").write_text(json.dumps(manifest), encoding="utf-8")
    (tmp_path / "perf_build_details.py").write_text(
        f"def source_digest(): return {'d' * 64!r}\n"
        f"def extension_details(): return {extension!r}\n", encoding="utf-8",
    )
    before = {path.name: path.read_bytes() for path in folder.iterdir()}
    env = {**os.environ, "PROFILING_TEST_PYTHON": Path(sys.executable).as_posix(),
           "COSMOS_URI": "https://example.invalid", "COSMOS_DATABASE": "db", "COSMOS_CONTAINER": "items",
           "PROFILING_SESSION_ID": STAMP, "PROFILING_CONFIG_SHA256": "same"}
    command = (
        'source ./profiling_common.sh\n'
        'python3() { "$PROFILING_TEST_PYTHON" "$@"; }\n'
        'profiling_verify_extension_build() { return 0; }\n'
        'profiling_load_session "$PWD/session" || exit $?\n'
        'printf "loaded=%s\\n" "$PROFILING_SESSION_ID"\n'
        'python3 -c \'import os; print("exported=" + os.environ["PROFILING_SESSION_ID"])\'\n'
    )
    result = subprocess.run([bash_executable(), "-c", command], cwd=tmp_path, env=env,
                            capture_output=True, text=True, timeout=15)
    valid = (saved_name != "missing" and manifest_id in (None, STAMP)
             and configuration_hash in (None, "same"))
    if valid:
        assert result.returncode == 0, result.stdout + result.stderr
        assert f"loaded={STAMP}" in result.stdout and f"exported={STAMP}" in result.stdout
    else:
        assert result.returncode != 0, result.stdout + result.stderr
        assert "ERROR:" in result.stderr
    assert before == {path.name: path.read_bytes() for path in folder.iterdir()}


@pytest.mark.parametrize("recorded, requested, accepted", [
    ("probe", None, True),
    ("customer", "customer", True),
    ("customer", None, False),
    ("probe", "customer", False),
])
def test_profiling_session_creation_uses_explicit_identifier(tmp_path, recorded, requested, accepted):
    shutil.copyfile(WORKLOADS / "profiling_create_session.sh", tmp_path / "profiling_create_session.sh")
    (tmp_path / "profiling_common.sh").write_text(
        "profiling_validate_phase() { return 0; }\n"
        "profiling_load_env() { return 0; }\n"
        "profiling_verify_extension_build() { return 0; }\n"
        "profiling_load_session() { source \"$1/session.env\"; }\n"
        'python3() { "$PROFILING_TEST_PYTHON" "$@"; }\n'
        'write_run_manifest() { python3 write-manifest.py "$@"; }\n',
        encoding="utf-8",
    )
    (tmp_path / "write-manifest.py").write_text(
        "import json, os, pathlib, sys\n"
        "folder, stamp, phase = sys.argv[1:]\n"
        "record = {'stamp': stamp, 'phase': phase, "
        "'profiling_session_id': os.environ['PROFILING_SESSION_ID'], 'build': {"
        "'git_commit': 'a'*40, 'driver_commit': 'b'*40, "
        "'binding_path': 'test.so', 'binding_python_commit': 'a'*40, "
        "'binding_driver_commit': 'b'*40, 'binding_has_operation_counter': 'True', "
        f"'binding_build_kind': '{recorded}'}}}}\n"
        "(pathlib.Path(folder) / f'manifest-{stamp}.json').write_text(json.dumps(record))\n",
        encoding="utf-8",
    )
    env = {**os.environ, "PROFILING_TEST_PYTHON": Path(sys.executable).as_posix(),
           "COSMOS_DATABASE": "db", "COSMOS_CONTAINER": "items", "RUN_ID": "old-parent"}
    env.pop("PROFILING_BUILD_KIND", None)
    if requested:
        env["PROFILING_BUILD_KIND"] = requested
    result = subprocess.run([bash_executable(), "profiling_create_session.sh", "test"], cwd=tmp_path,
                            env=env, capture_output=True, text=True, timeout=15)
    if not accepted:
        assert result.returncode != 0, result.stdout + result.stderr
        assert f"loaded binding layer is a {recorded} build" in result.stdout
        return
    assert result.returncode == 0, result.stdout + result.stderr
    folder, = (tmp_path / "artifacts").iterdir()
    manifest_path, = folder.glob("manifest-*.json")
    manifest = json.loads(manifest_path.read_text())
    identifier = manifest["profiling_session_id"]
    assert manifest["stamp"] == identifier and folder.name == f"test-{identifier}"
    settings = (folder / "session.env").read_text()
    assert f'export PROFILING_SESSION_ID="{identifier}"' in settings
    assert "PROFILING_SESSION_DIR=" in settings and "PROFILING_SESSION_LABEL=" in settings
    assert not any(name in settings for name in ("RUN_ID", "ARTIFACTS", "PERF_PHASE"))
    assert f"profiling_session_id={identifier}" in (folder / "run.txt").read_text()
    assert f"--profiling-session-id {identifier}" in result.stdout


@pytest.mark.parametrize("name", ["latency_report", "client_service_duration_report", "perf_validate"])
@pytest.mark.parametrize("flag", ["--profiling-session-id", "--run-id", "--stamp"])
def test_profiling_report_identifier_selects_existing_rows(modules, monkeypatch, name, flag):
    module = modules[name]
    selections = []

    class SelectedRows(Rows):
        def query_items(self, query, **kwargs):
            assert "ENDSWITH" in query
            assert kwargs["parameters"][-1]["value"] == STAMP
            selections.append(kwargs["parameters"][-1]["value"])
            return []

    monkeypatch.setattr(module, "_connect", lambda: (
        nullcontext(SelectedRows()) if name == "perf_validate" else SelectedRows()
    ))
    monkeypatch.setattr(sys, "argv", [name, flag, STAMP])
    with pytest.raises(SystemExit) as exc:
        module.main()
    assert exc.value.code != 0  # No measurements, rather than an argument or selector failure.
    assert selections


@pytest.mark.parametrize("name", ["latency_report", "client_service_duration_report", "perf_validate"])
def test_profiling_report_rejects_conflicting_identifier_flags(modules, monkeypatch, name):
    def unexpected_connection():
        pytest.fail("Conflicting identifiers must fail before contacting the results container")

    module = modules[name]
    monkeypatch.setattr(module, "_connect", unexpected_connection)
    monkeypatch.setattr(sys, "argv", [
        name, "--profiling-session-id", STAMP, "--run-id", "20260918-120000000"])
    with pytest.raises(SystemExit) as exc:
        module.main()
    assert exc.value.code == 2


@pytest.mark.parametrize("outcome", ["pass", "fail", "missing", "query-error", "container-error"])
def test_integrity_report_closes_results_client(modules, monkeypatch, outcome):
    module = modules["perf_validate"]
    events = []

    class Client:
        def __init__(self, uri, key):
            assert (uri, key) == ("https://example.invalid", "test-key")

        def __enter__(self):
            events.append("enter")
            return self

        def __exit__(self, *exc):
            events.append("close")

        def get_database_client(self, _):
            return self

        def get_container_client(self, _):
            if outcome == "container-error":
                raise RuntimeError("container setup failed")
            return Rows()

    def quality(*_):
        if outcome == "query-error":
            raise RuntimeError("query failed")
        return outcome != "fail", []

    monkeypatch.setenv("RESULTS_COSMOS_URI", "https://example.invalid")
    monkeypatch.setenv("RESULTS_COSMOS_KEY", "test-key")
    monkeypatch.setattr(module, "CosmosClient", Client)
    monkeypatch.setattr(module, "_latest_run_id", lambda *_: "")
    monkeypatch.setattr(module, "check_quality", quality)
    for name in ("check_continuity", "check_warnings", "check_backend_execution", "check_completion"):
        monkeypatch.setattr(module, name, lambda *_, **__: (True, []))
    monkeypatch.setattr(sys, "argv", ["perf_validate"] + (
        [] if outcome == "missing" else ["--run-id", STAMP]
    ))
    expected = RuntimeError if outcome.endswith("error") else SystemExit
    with pytest.raises(expected) as exc:
        module.main()
    if expected is SystemExit:
        assert exc.value.code == {"pass": 0, "fail": 1, "missing": 2}[outcome]
    assert events == ["enter", "close"]


@pytest.mark.parametrize("outcome", [0, 1, 2, "query-error", "container-error"])
def test_latency_report_closes_results_client(modules, monkeypatch, outcome):
    module = modules["latency_report"]
    events = []

    class Client:
        def __init__(self, uri, key):
            assert (uri, key) == ("https://example.invalid", "test-key")

        def __enter__(self):
            events.append("enter")
            return self

        def __exit__(self, *exc):
            events.append("close")

        def get_database_client(self, _):
            return self

        def get_container_client(self, _):
            if outcome == "container-error":
                raise RuntimeError("container setup failed")
            return Rows()

    def report(*_):
        if outcome == "query-error":
            raise RuntimeError("query failed")
        raise SystemExit(outcome)

    monkeypatch.setenv("RESULTS_COSMOS_URI", "https://example.invalid")
    monkeypatch.setenv("RESULTS_COSMOS_KEY", "test-key")
    monkeypatch.setattr(module, "CosmosClient", Client)
    monkeypatch.setattr(module, "_run_report", report)
    monkeypatch.setattr(sys, "argv", ["latency_report", "--run-id", STAMP])
    with pytest.raises(RuntimeError if isinstance(outcome, str) else SystemExit) as exc:
        module.main()
    if isinstance(outcome, int):
        assert exc.value.code == outcome
    assert events == ["enter", "close"]


@pytest.mark.parametrize("name,workload", [
    ("mixed_report", "mixed-blend-driver"),
    ("coldstart_report", "cold-read-driver"),
])
@pytest.mark.parametrize("latest", [True, False])
def test_report_queries_use_open_results_client(modules, monkeypatch, name, workload, latest):
    """The mixed and cold-start reports open the results client, run their queries, then
    close it. This works both when the report finds the latest run itself and when
    `--stamp` names the run. Only the client is fake; the connection helper is real.
    """
    workload_id = f"{workload}-{STAMP}"
    row = measurement(modules, workload_id=workload_id, cold_first_ms=1, cold_first_n_ms=[1, 2])
    events = []

    class Client:
        def __enter__(self):
            events.append("open")
            return self

        def __exit__(self, *_):
            events.append("close")

        def get_database_client(self, _):
            return self

        def get_container_client(self, _):
            return self

        def query_items(self, *args, **kwargs):
            events.append("query")
            if latest and events.count("query") == 1:
                return [workload_id]
            return [row]

    monkeypatch.setenv("RESULTS_COSMOS_URI", "https://example.invalid")
    monkeypatch.setenv("RESULTS_COSMOS_KEY", "test-key")
    monkeypatch.setattr(modules["latency_report"], "CosmosClient", lambda uri, key: Client())
    monkeypatch.setattr(sys, "argv", [name] if latest else [name, "--stamp", STAMP])
    with pytest.raises(SystemExit) as result:
        modules[name].main()
    assert result.value.code == 0
    assert events == ["open"] + ["query"] * (2 if latest else 1) + ["close"]


@pytest.mark.parametrize("kind, has_counters, passes", [
    ("probe", True, True),
    ("probe", False, False),
    ("customer", False, True),
    ("customer", True, False),
])
def test_build_check_matches_requested_build_kind(monkeypatch, kind, has_counters, passes):
    import types
    import azure.cosmos as sdk

    counters = {name: (lambda: 0) for name in (
        "_debug_operation_count", "_debug_attempt_count", "_debug_retry_count")}
    extension = types.SimpleNamespace(__file__="synthetic-extension", **(counters if has_counters else {}))
    monkeypatch.setattr(sdk, "_rust", extension, raising=False)
    monkeypatch.setenv("PROFILING_BUILD_KIND", kind)
    code = compile(embedded_python("profiling_build_extension.sh"), "build-check", "exec")
    if passes:
        exec(code, {})
    else:
        with pytest.raises(SystemExit) as exc:
            exec(code, {})
        assert exc.value.code == 1


@pytest.mark.parametrize("names, kind", [
    (("_debug_operation_count", "_debug_attempt_count", "_debug_retry_count"), "probe"),
    ((), "customer"),
    (("_debug_operation_count",), "unknown"),
])
@pytest.mark.usefixtures("workload_path")
def test_binding_build_kind_follows_counter_exports(monkeypatch, names, kind):
    import types
    import azure.cosmos as sdk
    import perf_backend_counters

    extension = types.SimpleNamespace(**{name: (lambda: 0) for name in names})
    monkeypatch.setattr(sdk, "_rust", extension, raising=False)
    assert perf_backend_counters.binding_build_kind() == kind


@pytest.mark.parametrize("paths", [["/partition_key"], ["/id"], [], ["/partition_key", "/id"], None])
def test_target_checks_results_container_schema(monkeypatch, paths):
    import azure.cosmos as sdk
    from azure.cosmos.exceptions import CosmosResourceNotFoundError

    closed = []

    class Client:
        def __init__(self, uri, key, **kwargs):
            assert (uri, key, kwargs) == (
                "https://results.invalid", "synthetic-key", {})

        def get_database_client(self, database):
            assert database == "results-db"
            return self

        def get_container_client(self, container):
            assert container == "results"
            return self

        def read(self):
            if paths is None:
                raise CosmosResourceNotFoundError(status_code=404, message="missing results container")
            return {"partitionKey": {"paths": paths}}

        def close(self):
            closed.append(True)

    monkeypatch.setattr(sdk, "CosmosClient", Client)
    for name, value in {"URI": "https://results.invalid", "KEY": "synthetic-key",
                        "DATABASE": "results-db", "CONTAINER": "results"}.items():
        monkeypatch.setenv("RESULTS_COSMOS_" + name, value)
    code = compile(embedded_python("profiling_check_target.sh", 1), "results-check", "exec")
    if paths == ["/partition_key"]:
        exec(code, {})
    elif paths is None:
        with pytest.raises(CosmosResourceNotFoundError):
            exec(code, {})
    else:
        with pytest.raises(SystemExit, match="partition-key mismatch"):
            exec(code, {})
    assert closed == [True]


@pytest.mark.parametrize("override", [False, True])
def test_baseline_keeps_validated_target_and_range(tmp_path, override):
    script = "profiling_run_read_baseline.sh"
    shutil.copyfile(WORKLOADS / script, tmp_path / script)
    (tmp_path / "profiling_common.sh").write_text(
        "profiling_load_env() { :; }\n"
        "profiling_load_session() { :; }\n"
        "perf_require_positive() { :; }\n"
        "profiling_require_read_workload() { :; }\n"
        "perf_create_log_dir() { mkdir \"$1\"; }\n"
        "write_run_manifest() { echo \"$WORKLOAD_ARRIVAL_RATE\" > manifest-rate.txt; }\n"
        "perf_check_run() { :; }\n"
        "python3() { printf '%s\\n' \"$*\" > report-arguments.txt; }\n"
        "timeout() { printf '%s\\n' \"$COSMOS_DATABASE/$COSMOS_CONTAINER/"
        "$COSMOS_MAX_ITEM_INDEX/$WORKLOAD_ARRIVAL_RATE\" >> launched.txt; }\n",
        encoding="utf-8",
    )
    env = {**os.environ, "PROFILING_SESSION_ID": STAMP, "PROFILING_SESSION_DIR": tmp_path.as_posix(),
           "COSMOS_DATABASE": "verified-db", "COSMOS_CONTAINER": "verified-container",
           "COSMOS_MAX_ITEM_INDEX": "42", "WORKLOAD_ARRIVAL_RATE": "100",
           "RESULTS_COSMOS_DATABASE": "results-db", "RESULTS_COSMOS_CONTAINER": "results",
           "BASELINE_COMPARISONS": "1"}
    for name in ("BASELINE_DATABASE", "BASELINE_CONTAINER", "BASELINE_READ_RPS"):
        env.pop(name, None)
    if override:
        env["BASELINE_DATABASE"] = "not-verified"
    result = subprocess.run([bash_executable(), script, "1"], cwd=tmp_path, env=env,
                            capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr
    assert (tmp_path / "launched.txt").read_text().splitlines() == [
        "verified-db/verified-container/42/100",
    ]
    assert (tmp_path / "manifest-rate.txt").read_text().strip() == "100"
    assert "--expected-rps 100" in (tmp_path / "report-arguments.txt").read_text()
    assert "--latency-metric sdk-call" in (tmp_path / "report-arguments.txt").read_text()
    arguments = (tmp_path / "report-arguments.txt").read_text().split()
    assert arguments[arguments.index("--max-p99-ms") + 1] == "4"


@pytest.fixture
def baseline_batch(tmp_path):
    folder = tmp_path / "batch workspace"
    folder.mkdir()
    for script in ("profiling_run_read_baseline.sh", "profiling_create_session.sh", "perf_common.sh"):
        shutil.copyfile(WORKLOADS / script, folder / script)
    (folder / "profiling_common.sh").write_text(
        """source ./perf_common.sh
profiling_load_env() { :; }
profiling_validate_phase() { :; }
profiling_require_read_workload() { :; }
profiling_verify_extension_build() {
  if [[ "${BATCH_FAIL_STAGE:-}" == create ]]; then
    echo "ERROR: simulated session creation failure" >&2
    return 1
  fi
}
profiling_load_session() {
  if [[ -f setup-changed.txt ]]; then
    echo "ERROR: simulated changed source/configuration" >&2
    return 1
  fi
  source "$1/session.env"
  if [[ "${BATCH_FAIL_STAGE:-}" == ambiguous && "$PROFILING_SESSION_LABEL" == read-baseline ]]; then
    echo "artifacts=unexpected-second-directory"
  fi
}
write_run_manifest() { python3 write-manifest.py "$@"; }
perf_check_run() {
  echo "$2/$3" >> integrity-calls.txt
  [[ "${BATCH_FAIL_STAGE:-}" != integrity || $(wc -l < integrity-calls.txt) -ne 2 ]]
}
python3() {
  if [[ "$1" == latency_report.py ]]; then
    echo "$*" >> report-calls.txt
    if [[ "${BATCH_FAIL_STAGE:-}" == changed ]]; then touch setup-changed.txt; fi
    [[ "${BATCH_FAIL_STAGE:-}" != report || $(wc -l < report-calls.txt) -ne 2 ]]
  else
    "$PROFILING_TEST_PYTHON" "$@"
  fi
}
timeout() {
  echo "$PROFILING_SESSION_ID/$PERF_WORKLOAD_ID/$COSMOS_DATABASE/$COSMOS_CONTAINER/$COSMOS_MAX_ITEM_INDEX/$WORKLOAD_ARRIVAL_RATE/$*" >> launched.txt
  if [[ "${BATCH_FAIL_STAGE:-}" == interrupt ]]; then kill -TERM "$PPID"; fi
  [[ "${BATCH_FAIL_STAGE:-}" != process || $(wc -l < launched.txt) -ne 2 ]]
}
""", encoding="utf-8")
    (folder / "write-manifest.py").write_text(
        "import json, os, pathlib, sys\n"
        "folder, stamp, phase = sys.argv[1:]\n"
        "record = {'stamp': stamp, 'phase': phase, "
        "'profiling_session_id': os.environ['PROFILING_SESSION_ID'], 'build': {"
        "'git_commit': 'a'*40, 'driver_commit': 'b'*40, "
        "'binding_path': 'test.so', 'binding_python_commit': 'a'*40, "
        "'binding_driver_commit': 'b'*40, 'binding_has_operation_counter': 'True', "
        "'binding_build_kind': 'probe'}}\n"
        "(pathlib.Path(folder) / f'manifest-{stamp}.json').write_text(json.dumps(record))\n",
        encoding="utf-8")
    source = folder / "prepared-session"
    source.mkdir()
    (source / "session.env").write_text(
        f'export PROFILING_SESSION_ID="{STAMP}"\n'
        'export PROFILING_SESSION_DIR="$PWD/prepared-session"\n'
        'export PROFILING_SESSION_LABEL="read-preparation"\n', encoding="utf-8")
    (source / "preparation-completion.txt").write_text("preparation_complete=true\n", encoding="utf-8")
    env = {name: value for name, value in os.environ.items()
           if not name.startswith(("BASELINE_", "PROFILING_", "BATCH_FAIL_"))}
    env.update({
        "PROFILING_SESSION_ID": STAMP, "PROFILING_SESSION_DIR": source.as_posix(),
        "PROFILING_TEST_PYTHON": Path(sys.executable).as_posix(),
        "COSMOS_DATABASE": "verified-db", "COSMOS_CONTAINER": "verified-items",
        "COSMOS_MAX_ITEM_INDEX": "42", "WORKLOAD_ARRIVAL_RATE": "250",
        "RESULTS_COSMOS_DATABASE": "results-db", "RESULTS_COSMOS_CONTAINER": "results",
    })
    return folder, env


def run_baseline_batch(folder, env):
    return subprocess.run(
        [bash_executable(), "profiling_run_read_baseline.sh", "480"],
        cwd=folder, env=env, capture_output=True, text=True, timeout=60)


def read_baseline_batch(folder):
    batch = folder / "prepared-session" / f"baseline-batch-{STAMP}"
    summary = dict(line.split("=", 1) for line in (batch / "batch-summary.env").read_text().splitlines())
    rows = [line.split("\t") for line in (batch / "comparisons.tsv").read_text().splitlines()[1:]]
    return summary, rows


@pytest.mark.parametrize("count", [None, "3"])
def test_baseline_batch_isolates_sessions_and_retains_evidence(baseline_batch, count):
    folder, env = baseline_batch
    if count is not None:
        env["BASELINE_COMPARISONS"] = count
    result = run_baseline_batch(folder, env)
    assert result.returncode == 0, result.stdout + result.stderr
    expected = int(count or 5)
    summary, rows = read_baseline_batch(folder)
    assert summary["requested_comparisons"] == summary["completed_comparisons"] == str(expected)
    assert summary["passed_comparisons"] == summary["attempted_comparisons"] == str(expected)
    assert summary["status"] == "passed" and summary["exit_status"] == "0"
    assert summary["duration_seconds_per_backend"] == "480"
    assert len(rows) == expected and len({row[1] for row in rows}) == expected
    assert rows[0][1] == STAMP
    calls = (folder / "launched.txt").read_text().splitlines()
    assert len(calls) == expected
    report_calls = (folder / "report-calls.txt").read_text().splitlines()
    assert len(report_calls) == expected
    assert all("--latency-metric sdk-call" in call for call in report_calls)
    for index, row in enumerate(rows):
        number, identifier, _, status, rc = row
        assert number == str(index + 1) and status == "passed" and rc == "0"
        session = folder / "prepared-session" if index == 0 else folder / "artifacts" / f"read-baseline-{identifier}"
        logs = session / f"light-load-baseline-{identifier}"
        assert (session / "session.env").is_file()
        assert (logs / "baseline-run.log").is_file()
        assert (logs / "latency-report.txt").is_file()
        assert (logs / f"manifest-{identifier}.json").is_file()
        workload_id = f"baseline-read-driver-{identifier}"
        assert (logs / "expected-workloads.txt").read_text().splitlines() == [workload_id]
        assert calls[index].startswith(f"{identifier}/{workload_id}/verified-db/verified-items/42/250/")
        assert "480s python3 workload.py" in calls[index]
    assert (folder / "prepared-session" / "preparation-completion.txt").read_text() == "preparation_complete=true\n"


@pytest.mark.parametrize("stage,completed", [
    ("process", 2), ("integrity", 2), ("report", 2), ("create", 1), ("changed", 1), ("ambiguous", 1),
])
def test_baseline_batch_stops_after_failure(baseline_batch, stage, completed):
    folder, env = baseline_batch
    env["BATCH_FAIL_STAGE"] = stage
    result = run_baseline_batch(folder, env)
    assert result.returncode != 0, result.stdout + result.stderr
    summary, rows = read_baseline_batch(folder)
    assert summary["requested_comparisons"] == "5"
    assert summary["attempted_comparisons"] == "2"
    assert summary["completed_comparisons"] == str(completed)
    assert summary["passed_comparisons"] == "1" and summary["status"] == "failed"
    assert len(rows) == 2 and rows[0][3] == "passed"
    assert rows[1][3] == ("setup_failed" if completed == 1 else "failed")
    assert len((folder / "launched.txt").read_text().splitlines()) == completed
    assert "ERROR:" in result.stderr + result.stdout


def test_baseline_single_comparison_preserves_original_layout(baseline_batch):
    folder, env = baseline_batch
    env["BASELINE_COMPARISONS"] = "1"
    result = run_baseline_batch(folder, env)
    assert result.returncode == 0, result.stdout + result.stderr
    session = folder / "prepared-session"
    assert (session / f"light-load-baseline-{STAMP}" / "latency-report.txt").is_file()
    assert not (session / f"baseline-batch-{STAMP}").exists()
    assert not (folder / "artifacts").exists()
    assert len((folder / "launched.txt").read_text().splitlines()) == 1


def test_baseline_batch_records_interruption(baseline_batch):
    folder, env = baseline_batch
    env["BATCH_FAIL_STAGE"] = "interrupt"
    result = run_baseline_batch(folder, env)
    assert result.returncode == 143, result.stdout + result.stderr
    summary, rows = read_baseline_batch(folder)
    assert summary["status"] == "failed" and summary["passed_comparisons"] == "0"
    assert summary["attempted_comparisons"] == "1"
    assert len(rows) == 1 and rows[0][3:] == ["interrupted", "143"]


def test_baseline_batch_refuses_existing_evidence(baseline_batch):
    folder, env = baseline_batch
    env["BASELINE_COMPARISONS"] = "2"
    first = run_baseline_batch(folder, env)
    assert first.returncode == 0, first.stdout + first.stderr
    batch = folder / "prepared-session" / f"baseline-batch-{STAMP}"
    before = {path.name: path.read_bytes() for path in batch.iterdir()}
    calls = (folder / "launched.txt").read_bytes()
    second = run_baseline_batch(folder, env)
    assert second.returncode != 0
    assert before == {path.name: path.read_bytes() for path in batch.iterdir()}
    assert calls == (folder / "launched.txt").read_bytes()


@pytest.mark.parametrize("count", ["", "0", "-1", "1.5", "abc", "05", "1+1", "18446744073709551617"])
def test_baseline_rejects_invalid_comparison_count_before_setup(tmp_path, count):
    script = "profiling_run_read_baseline.sh"
    shutil.copyfile(WORKLOADS / script, tmp_path / script)
    result = subprocess.run(
        [bash_executable(), script], cwd=tmp_path,
        env={**os.environ, "BASELINE_COMPARISONS": count},
        capture_output=True, text=True, timeout=15)
    assert result.returncode == 2
    assert "BASELINE_COMPARISONS" in result.stderr
    assert "profiling_common.sh" not in result.stderr


def profiling_config_test_setup(tmp_path):
    template = (WORKLOADS / "profiling_config.env.template").read_text()
    values = {
        "COSMOS_URI": "https://test.invalid/", "COSMOS_DATABASE": "db", "COSMOS_CONTAINER": "items",
        "RESULTS_COSMOS_URI": "https://results.invalid/",
        "RESULTS_COSMOS_DATABASE": "db", "RESULTS_COSMOS_CONTAINER": "results",
    }
    for name, value in values.items():
        template = template.replace(f'export {name}=""', f'export {name}="{value}"')
    config = tmp_path / "profiling_config.env"
    config.write_text(template, encoding="utf-8")
    env = {name: value for name, value in os.environ.items() if not name.startswith(
        ("COSMOS_", "RESULTS_", "WORKLOAD_", "PERF_", "PROFILING_", "BASELINE_", "EXPECT_", "MEMRAY_"))}
    env["PROFILING_TEST_PYTHON"] = Path(sys.executable).as_posix()
    prefix = (
        'set -u\nexport HOME="$PWD"\n'
        f'source "{(WORKLOADS / "profiling_common.sh").as_posix()}"\n'
        'python3() { "$PROFILING_TEST_PYTHON" "$@"; }\n'
    )
    return config, env, prefix


@pytest.mark.parametrize("inherited", [None, "250", "350", ""])
def test_profiling_config_is_authoritative(tmp_path, inherited):
    import hashlib
    config, env, prefix = profiling_config_test_setup(tmp_path)
    if inherited is not None:
        env["WORKLOAD_ARRIVAL_RATE"] = inherited
    result = subprocess.run(
        [bash_executable(), "-c", prefix + 'profiling_load_config || exit $?\n'
         'printf "%s/%s/%s" "$WORKLOAD_ARRIVAL_RATE" "$WORKLOAD_MAX_INFLIGHT" "$PROFILING_CONFIG_SHA256"'],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=15)
    if inherited in (None, "250"):
        assert result.returncode == 0, result.stdout + result.stderr
        assert result.stdout == f"250/10000/{hashlib.sha256(config.read_bytes()).hexdigest()}"
    else:
        assert result.returncode == 2
        assert "inherited WORKLOAD_ARRIVAL_RATE conflicts" in result.stderr


@pytest.mark.parametrize("current,legacy,expected", [
    (None, None, True), ("true", None, True), ("false", None, False),
    (None, "true", False), (None, "false", True),
    ("true", "false", True), ("false", "true", False),
    ("true", "true", None), ("false", "false", None),
    ("invalid", None, None), (None, "invalid", None), ("", None, None),
])
def test_lifecycle_python_and_shell_conversion(modules, tmp_path, current, legacy, expected):
    helper = importlib.import_module("workload_config_helpers")
    values = {}
    if current is not None:
        values["WORKLOAD_MANAGE_CLIENT_LIFECYCLE"] = current
    if legacy is not None:
        values["WORKLOAD_SKIP_CLOSE"] = legacy
    if expected is None:
        with pytest.raises(ValueError):
            helper.manage_client_lifecycle(values)
    else:
        assert helper.manage_client_lifecycle(values) is expected
    env = {key: value for key, value in os.environ.items() if key not in (
        "WORKLOAD_MANAGE_CLIENT_LIFECYCLE", "WORKLOAD_SKIP_CLOSE")}
    result = subprocess.run(
        [bash_executable(), "-c",
         f'source "{(WORKLOADS / "perf_common.sh").as_posix()}"\n'
         'perf_resolve_client_lifecycle || exit $?\n'
         '[[ ! -v WORKLOAD_SKIP_CLOSE ]] || exit 3\n'
         'printf "%s" "$WORKLOAD_MANAGE_CLIENT_LIFECYCLE"'],
        cwd=tmp_path, env={**env, **values}, capture_output=True, text=True, timeout=15)
    assert result.returncode == (2 if expected is None else 0), result.stderr
    if expected is not None:
        assert result.stdout == str(expected).lower()
        assert ("deprecated" in result.stderr) == (legacy is not None)


@pytest.mark.parametrize("file_current,file_legacy,inherited_current,inherited_legacy,expected", [
    ("true", None, None, None, "true"), ("false", None, None, None, "false"),
    (None, "false", None, None, "true"), (None, "true", None, None, "false"),
    ("true", "false", None, None, "true"), ("true", "true", None, None, None),
    ("true", None, None, "false", "true"), ("true", None, None, "true", None),
    (None, "false", "true", None, "true"), (None, "false", "false", None, None),
    (None, None, "true", None, None), (None, None, None, "false", None),
    ("true", None, None, "invalid", None), (None, "", None, None, None),
])
def test_lifecycle_config_file_remains_authoritative(
        tmp_path, file_current, file_legacy, inherited_current, inherited_legacy, expected):
    config, env, prefix = profiling_config_test_setup(tmp_path)
    text = config.read_text().replace("export WORKLOAD_MANAGE_CLIENT_LIFECYCLE=true\n", "")
    for name, value in (("WORKLOAD_MANAGE_CLIENT_LIFECYCLE", file_current),
                        ("WORKLOAD_SKIP_CLOSE", file_legacy)):
        if value is not None:
            text += f"\nexport {name}={value}\n"
    config.write_text(text)
    for name, value in (("WORKLOAD_MANAGE_CLIENT_LIFECYCLE", inherited_current),
                        ("WORKLOAD_SKIP_CLOSE", inherited_legacy)):
        if value is not None:
            env[name] = value
    result = subprocess.run(
        [bash_executable(), "-c", prefix + 'profiling_load_config || exit $?\n'
         '[[ ! -v WORKLOAD_SKIP_CLOSE ]] || exit 3\n'
         'printf "%s" "$WORKLOAD_MANAGE_CLIENT_LIFECYCLE"'],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=15)
    assert result.returncode == (2 if expected is None else 0), result.stdout + result.stderr
    if expected is not None:
        assert result.stdout == expected


@pytest.mark.parametrize("current,legacy,skip_close", [
    ("true", None, False), ("false", None, True), (None, "false", False), (None, "true", True),
])
def test_reporter_preserves_saved_skip_close_semantics(modules, monkeypatch, current, legacy, skip_close):
    for name, value in (("WORKLOAD_MANAGE_CLIENT_LIFECYCLE", current), ("WORKLOAD_SKIP_CLOSE", legacy)):
        monkeypatch.delenv(name, raising=False)
        if value is not None:
            monkeypatch.setenv(name, value)
    stats = modules["perf_stats"].Stats()
    reporter = modules["perf_reporter"].PerfReporter(
        stats, {"report_interval": 60, "workload_id": "test", "commit_sha": "x", "driver_commit": "y"})
    reporter._container = Rows()
    stats.record("ReadItem", 1)
    reporter.stop()
    assert reporter._container.rows[0]["config_skip_close"] is skip_close


@pytest.mark.parametrize("manage", [True, False])
@pytest.mark.parametrize("read_fails", [True, False])
def test_workload_lifecycle_controls_entry_and_exit(modules, monkeypatch, manage, read_fails):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    workload = importlib.import_module("workload")
    calls = []

    class Client:
        def __init__(self, *args, **kwargs):
            assert kwargs["user_agent_suffix"] == "profiling-test"
            assert "user_agent" not in kwargs
            calls.append("construct")

        async def __aenter__(self):
            calls.append("enter")
            return self

        async def __aexit__(self, *args):
            calls.append("exit")

        def get_database_client(self, name):
            return self

        def get_container_client(self, name):
            return self

    async def read(*args):
        calls.append("read")
        if read_fails:
            raise RuntimeError("read failed")

    reporter = SimpleNamespace(stop=lambda: calls.append("report"))
    for name, value in {
        "AsyncClient": Client, "WORKLOAD_MANAGE_CLIENT_LIFECYCLE": manage,
        "WORKLOAD_LOOP_LAG_MONITOR": False,
        "WORKLOAD_ARRIVAL_RATE": 1, "run_fixed_rate": read,
        "_start_reporter": lambda: (object(), reporter),
        "_install_async_stop": lambda event: None,
        "_wrap_backend_for_counting": lambda *args, **kwargs: None,
        "_maybe_freeze_gc": lambda logger: None,
        "get_user_agent_suffix": lambda client_id: "profiling-test",
    }.items():
        monkeypatch.setattr(workload, name, value)
    monkeypatch.setattr(workload.asyncio, "sleep", AsyncMock())
    if read_fails:
        with pytest.raises(RuntimeError, match="read failed"):
            asyncio.run(workload.run_workload_async("test", None))
    else:
        asyncio.run(workload.run_workload_async("test", None))
    assert calls == (["construct", "enter", "read", "exit", "report"] if manage
                     else ["construct", "read", "report"])


def test_sync_workload_uses_supported_application_label(modules, monkeypatch):
    workload = importlib.import_module("workload")

    class ConstructionChecked(Exception):
        pass

    def client(*args, **kwargs):
        assert kwargs["user_agent_suffix"] == "profiling-test"
        assert "user_agent" not in kwargs
        raise ConstructionChecked

    monkeypatch.setattr(workload, "SyncClient", client)
    monkeypatch.setattr(workload, "get_user_agent_suffix", lambda client_id: "profiling-test")
    monkeypatch.setattr(workload, "WORKLOAD_MIX", {})
    monkeypatch.setattr(workload, "_start_reporter", lambda: (None, None))
    monkeypatch.setattr(workload.signal, "signal", lambda *args: None)
    with pytest.raises(ConstructionChecked):
        workload.run_workload_sync("test", None)


@pytest.mark.parametrize("label", [
    "workload-123301-20261107-034202",
    "custom prefix/with spaces and a long application name",
    "customer-\N{SNOWMAN}",
])
def test_workload_application_label_obeys_native_limits(modules, monkeypatch, label):
    import re
    utils = modules["workload_utils"]
    monkeypatch.setattr(utils, "get_user_agent", lambda client_id: label)
    suffix = utils.get_user_agent_suffix("test")
    assert len(suffix) <= 25
    assert re.fullmatch(r"[A-Za-z0-9._~-]+", suffix)
    assert utils.get_user_agent_suffix("test") == suffix
    monkeypatch.setattr(utils, "get_user_agent", lambda client_id: label + "-other")
    assert utils.get_user_agent_suffix("test") != suffix


@pytest.mark.parametrize("invalid", [
    "missing-file", "missing-value", "empty-target", "zero-limit", "negative-rate", "wrong-boolean",
])
def test_profiling_config_rejects_missing_and_invalid_settings(tmp_path, invalid):
    config, env, prefix = profiling_config_test_setup(tmp_path)
    text = config.read_text()
    if invalid == "missing-file":
        config.rename(tmp_path / "perf_target.env")
    elif invalid == "missing-value":
        config.write_text(text.replace("export WORKLOAD_MAX_INFLIGHT=10000\n", ""))
        env["WORKLOAD_MAX_INFLIGHT"] = "10000"
    elif invalid == "empty-target":
        config.write_text(text.replace('export COSMOS_DATABASE="db"', 'export COSMOS_DATABASE=""'))
    elif invalid == "zero-limit":
        config.write_text(text.replace("WORKLOAD_MAX_INFLIGHT=10000", "WORKLOAD_MAX_INFLIGHT=0"))
    elif invalid == "negative-rate":
        config.write_text(text.replace("WORKLOAD_ARRIVAL_RATE=250", "WORKLOAD_ARRIVAL_RATE=-1"))
    elif invalid == "wrong-boolean":
        config.write_text(text.replace("WORKLOAD_USE_SYNC=false", "WORKLOAD_USE_SYNC=maybe"))
    result = subprocess.run([bash_executable(), "-c", prefix + "profiling_load_config"],
                            cwd=tmp_path, env=env, capture_output=True, text=True, timeout=15)
    assert result.returncode == 2, result.stdout + result.stderr
    assert "ERROR:" in result.stderr


@pytest.mark.parametrize("arguments,valid", [
    ("", False),
    ("--confirm-target https://wrong.invalid/ db items", False),
    ("--confirm-target https://test.invalid/ other items", False),
    ("--confirm-target https://test.invalid/ db other", False),
    ("--confirm-target https://test.invalid db items", True),
])
def test_target_confirmation_precedes_service_access(tmp_path, arguments, valid):
    _, env, prefix = profiling_config_test_setup(tmp_path)
    result = subprocess.run(
        [bash_executable(), "-c", prefix + 'profiling_load_config || exit $?\n'
         f'profiling_confirm_target {arguments} || exit $?\necho CONTACT_ALLOWED'],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=15)
    assert (result.returncode == 0) == valid, result.stdout + result.stderr
    assert ("CONTACT_ALLOWED" in result.stdout) == valid


@pytest.mark.parametrize("setting,value", [
    ("WORKLOAD_OPERATIONS", "patch"), ("WORKLOAD_USE_SYNC", "true"),
    ("WORKLOAD_NUM_CLIENTS", "2"), ("WORKLOAD_ARRIVAL_RATE", "0"),
    ("WORKLOAD_USE_PROXY", "true"), ("WORKLOAD_MANAGE_CLIENT_LIFECYCLE", "false"), ("PERF_ENABLED", "false"),
])
def test_read_workload_does_not_silently_replace_configuration(tmp_path, setting, value):
    config, env, prefix = profiling_config_test_setup(tmp_path)
    config.write_text(config.read_text() + f"\nexport {setting}={value}\n")
    result = subprocess.run(
        [bash_executable(), "-c", prefix + 'profiling_load_config || exit $?\n'
         'profiling_require_read_workload || exit $?\necho LAUNCH_ALLOWED'],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=15)
    assert result.returncode == 2
    assert "LAUNCH_ALLOWED" not in result.stdout


@pytest.mark.parametrize("script", ["profiling_check_target.sh", "profiling_prepare_test_items.sh"])
def test_target_scripts_refuse_unconfirmed_destination_before_python(tmp_path, script):
    shutil.copyfile(WORKLOADS / script, tmp_path / script)
    (tmp_path / "profiling_common.sh").write_text(
        "profiling_load_env() { :; }\n"
        "profiling_confirm_target() { echo 'ERROR: target not confirmed' >&2; return 2; }\n"
        "python3() { echo live >> live.txt; }\n", encoding="utf-8")
    result = subprocess.run([bash_executable(), script], cwd=tmp_path,
                            capture_output=True, text=True, timeout=15)
    assert result.returncode == 2
    assert not (tmp_path / "live.txt").exists()


def test_source_update_requires_explicit_commit_before_git(tmp_path):
    script = "profiling_update_source.sh"
    shutil.copyfile(WORKLOADS / script, tmp_path / script)
    (tmp_path / "profiling_common.sh").write_text(
        "git() { echo contacted >> git.txt; }\n", encoding="utf-8")
    result = subprocess.run([bash_executable(), script], cwd=tmp_path,
                            capture_output=True, text=True, timeout=15)
    assert result.returncode == 2
    assert not (tmp_path / "git.txt").exists()


@pytest.mark.parametrize("status_rc", [0, 1, 2])
def test_source_update_selects_exact_commit_without_building(tmp_path, status_rc):
    script = "profiling_update_source.sh"
    shutil.copyfile(WORKLOADS / script, tmp_path / script)
    commit = "a" * 40
    (tmp_path / "profiling_common.sh").write_text(
        'profiling_python_repo() { printf "%s" "$PWD"; }\n'
        f"profiling_repo_is_dirty() {{ return {status_rc}; }}\n"
        'git() { printf "%s\\n" "${*:3}" >> git.txt; '
        f'if [[ "$3" == rev-parse ]]; then echo {commit}; fi; }}\n',
        encoding="utf-8",
    )
    env = {key: value for key, value in os.environ.items() if key != "PROFILING_PYTHON_REF"}
    result = subprocess.run([bash_executable(), script, commit], cwd=tmp_path, env=env,
                            capture_output=True, text=True, timeout=15)
    if status_rc != 1:
        assert result.returncode == 2
        assert not (tmp_path / "git.txt").exists()
    else:
        assert result.returncode == 0, result.stdout + result.stderr
        assert (tmp_path / "git.txt").read_text().splitlines() == [
            f"fetch origin {commit}", f"checkout --detach {commit}", "rev-parse HEAD",
        ]


@pytest.mark.parametrize("preparation_rc", [0, 7])
def test_experiment_preparation_records_session_before_items(tmp_path, preparation_rc):
    script = "profiling_prepare_experiment.sh"
    shutil.copyfile(WORKLOADS / script, tmp_path / script)
    (tmp_path / "profiling_common.sh").write_text(
        "profiling_load_env() { :; }\n"
        "profiling_confirm_target() { echo confirmed >> order.txt; }\n"
        "profiling_load_session() { echo restored >> order.txt; }\n", encoding="utf-8")
    (tmp_path / "profiling_create_session.sh").write_text(
        'echo created >> order.txt\nmkdir evidence\nprintf "artifacts=%s/evidence\\n" "$PWD"\n',
        encoding="utf-8")
    (tmp_path / "profiling_prepare_test_items.sh").write_text(
        'echo prepared >> order.txt\nprintf "%s\\n" "$*" > confirmation.txt\n'
        f"echo preparation-output\nexit {preparation_rc}\n", encoding="utf-8")
    arguments = ["--confirm-target", "https://test.invalid/", "db", "items"]
    env = {key: value for key, value in os.environ.items()
           if key not in ("PROFILING_SKIP_BUILD", "PROFILING_SKIP_SOURCE_UPDATE")}
    result = subprocess.run([bash_executable(), script, *arguments], cwd=tmp_path, env=env,
                            capture_output=True, text=True, timeout=15)
    assert (result.returncode == 0) == (preparation_rc == 0), result.stdout + result.stderr
    assert (tmp_path / "order.txt").read_text().splitlines() == (
        ["confirmed", "created", "restored", "prepared"] + (["restored"] if preparation_rc == 0 else []))
    assert (tmp_path / "confirmation.txt").read_text().strip() == " ".join(arguments)
    assert (tmp_path / "evidence" / "test-item-preparation.log").read_text().strip() == "preparation-output"
    assert (tmp_path / "evidence" / "session-creation.log").is_file()
    assert (tmp_path / "evidence" / "preparation-completion.txt").exists() == (preparation_rc == 0)


@pytest.mark.parametrize("arguments", ["", "first second", "../other"])
def test_activation_requires_explicit_session_before_loading_environment(tmp_path, arguments):
    shutil.copyfile(WORKLOADS / "profiling_load_session.sh", tmp_path / "profiling_load_session.sh")
    (tmp_path / "profiling_common.sh").write_text(
        "profiling_load_env() { echo loaded >> loaded.txt; }\n", encoding="utf-8")
    result = subprocess.run([bash_executable(), "-c", f"source ./profiling_load_session.sh {arguments}"],
                            cwd=tmp_path, capture_output=True, text=True, timeout=15)
    assert result.returncode != 0
    assert "ERROR:" in result.stderr
    assert not (tmp_path / "loaded.txt").exists()


@pytest.mark.parametrize("script", [
    "profiling_run_read_baseline.sh", "profiling_capture_py_spy.sh", "profiling_capture_memray.sh",
])
def test_measurement_scripts_do_not_select_newest_session(tmp_path, script):
    shutil.copyfile(WORKLOADS / script, tmp_path / script)
    (tmp_path / "profiling_common.sh").write_text("", encoding="utf-8")
    (tmp_path / "profiling_load_session.sh").write_text("echo selected >> selected.txt\n", encoding="utf-8")
    env = {key: value for key, value in os.environ.items()
           if key != "PROFILING_SESSION_DIR" and not key.startswith("BASELINE_")}
    invocation = f"bash ./{script}" if script == "profiling_run_read_baseline.sh" else f"source ./{script}"
    result = subprocess.run([bash_executable(), "-c", invocation], cwd=tmp_path, env=env,
                            capture_output=True, text=True, timeout=15)
    assert result.returncode == 2, result.stdout + result.stderr
    assert "intended profiling session" in result.stderr
    assert not (tmp_path / "selected.txt").exists()


@pytest.mark.parametrize("script", ["profiling_capture_py_spy.sh", "profiling_capture_memray.sh"])
def test_captures_preserve_configuration_before_launch(tmp_path, script):
    shutil.copyfile(WORKLOADS / script, tmp_path / script)
    (tmp_path / "profiling_common.sh").write_text(
        "profiling_load_env() { :; }\nprofiling_load_session() { :; }\n"
        "profiling_require_read_workload() { :; }\nperf_require_positive() { :; }\n"
        "py-spy() { :; }\n"
        "timeout() { echo launched >> launched.txt; return 1; }\n"
        "python3() { if [[ \"$1\" != -c ]]; then echo launched >> launched.txt; fi; }\n"
        "write_run_manifest() {\n"
        ' printf "%s/%s/%s/%s/%s\\n" "$WORKLOAD_ARRIVAL_RATE" "$WORKLOAD_MAX_INFLIGHT" '
        '"$PERF_REPORT_INTERVAL" "$WORKLOAD_LOOP_LAG_MONITOR" "$WORKLOAD_GC_FREEZE" > settings.txt\n'
        " return 1\n}\n", encoding="utf-8")
    env = {**os.environ, "PROFILING_SESSION_DIR": tmp_path.as_posix(), "WORKLOAD_ARRIVAL_RATE": "123",
           "WORKLOAD_MAX_INFLIGHT": "7", "PERF_REPORT_INTERVAL": "17",
           "WORKLOAD_LOOP_LAG_MONITOR": "true", "WORKLOAD_GC_FREEZE": "true"}
    env.pop("WORKLOAD_PID", None)
    result = subprocess.run([bash_executable(), "-c", f"source ./{script}"], cwd=tmp_path, env=env,
                            capture_output=True, text=True, timeout=15)
    assert result.returncode == 2, result.stdout + result.stderr
    assert (tmp_path / "settings.txt").read_text().strip() == "123/7/17/true/true"
    assert not (tmp_path / "launched.txt").exists()


@pytest.mark.parametrize("summary,accepted", [
    ("Samples: 21101 Errors: 0", True),
    ("Samples: 21101 Errors: 21", False),
    ("Samples: 0 Errors: 0", False),
    ("Samples: 21101 Errors: 01", False),
    ("Samples: 21101 Errors: 0 trailing text", False),
    ("recording ended without a summary", False),
    ("behind in sampling\nSamples: 21101 Errors: 0", False),
    ("failed to read\nSamples: 21101 Errors: 0", False),
])
def test_py_spy_capture_requires_error_free_sample_summary(tmp_path, summary, accepted):
    script = (WORKLOADS / "profiling_capture_py_spy.sh").read_text(encoding="utf-8")
    start = script.index('if [[ "${_py_spy_failed}" -eq 0 ]]; then\n'
                         '  echo "=== Recording Python-visible stacks')
    end = script.index('if [[ "${_py_spy_failed}" -eq 0 ]]; then\n'
                       '  echo "=== Capturing one searchable', start)
    (tmp_path / "summary.txt").write_text(summary + "\n", encoding="utf-8")
    command = (
        'py-spy() {\n'
        ' test "$RUST_LOG" = warn || return 8\n'
        ' printf "<svg>workload</svg>\\n" > "$PY_SPY_SVG"\n'
        ' cat summary.txt\n'
        '}\n'
        '_py_spy_failed=0\nWORKLOAD_PID=123\nPY_SPY_DURATION=60\nPY_SPY_RATE=100\n'
        'PY_SPY_SVG=recording.svg\nPY_SPY_LOG=recording.log\n'
        + script[start:end] + '\nexit "$_py_spy_failed"\n'
    )
    result = subprocess.run([bash_executable(), "-c", command], cwd=tmp_path,
                            capture_output=True, text=True, timeout=15)
    assert (result.returncode == 0) == accepted, result.stdout + result.stderr
    assert (tmp_path / "recording.svg").exists()
    assert (tmp_path / "recording.log").read_text().strip() == summary
    if not accepted:
        assert "ERROR:" in result.stderr


@pytest.mark.parametrize("authorized", [True, False])
def test_perf_capture_uses_command_permission_and_never_password_validation(tmp_path, authorized):
    shutil.copyfile(WORKLOADS / "profiling_capture_perf.sh", tmp_path / "profiling_capture_perf.sh")
    (tmp_path / "smaps-before.txt").write_text("before\n", encoding="utf-8")
    (tmp_path / "profiling_common.sh").write_text(
        'WORKLOAD_PID=123\nPROFILING_SESSION_DIR="$PWD"\n'
        f'PROFILING_CAPTURE_ID={STAMP}\n'
        'workload_is_running() { return 0; }\n'
        'cleanup_workload() { WORKLOAD_RC=0; echo cleaned > cleanup.txt; }\n'
        'sudo() {\n'
        ' printf "%s\\n" "$*" >> sudo.txt\n'
        ' [[ "$1" == -n && "$2" == perf ]] || return 98\n'
        ' shift 2\n'
        ' if [[ "$1" == --version ]]; then\n'
        f'  return {0 if authorized else 1}\n'
        ' fi\n'
        ' if [[ "$1" == record ]]; then\n'
        '  echo perf-data > perf.data\n'
        ' elif [[ "$1" == report ]]; then\n'
        '  echo python3\n'
        ' else return 99\n'
        ' fi\n'
        '}\n'
        'perf() { return 99; }\n'
        'pidstat() { echo process-data; }\n'
        'c++filt() { command cat; }\n'
        'cat() { if [[ "$1" == /proc/*/smaps_rollup ]]; then echo after; else command cat "$@"; fi; }\n'
        'ps() { echo threads; }\n'
        'python3() { echo health-or-integrity; }\n',
        encoding="utf-8",
    )
    env = {key: value for key, value in os.environ.items() if not key.startswith("PERF_CAPTURE_")}
    result = subprocess.run([bash_executable(), "-c", "source ./profiling_capture_perf.sh"],
                            cwd=tmp_path, env=env, capture_output=True, text=True, timeout=15)
    assert (result.returncode == 0) == authorized, result.stdout + result.stderr
    assert (tmp_path / "cleanup.txt").read_text().strip() == "cleaned"
    commands = (tmp_path / "sudo.txt").read_text().splitlines()
    assert commands[0] == "-n perf --version"
    assert len(commands) == (3 if authorized else 1)
    assert all(command.startswith("-n perf ") for command in commands)
    if authorized:
        assert commands[1].startswith("-n perf record ")
        assert commands[2].startswith("-n perf report ")
        assert (tmp_path / "profile-integrity.txt").exists()


def test_transport_check_rejects_saved_target_mismatch_before_read(tmp_path):
    script = "profiling_check_driver_transport.sh"
    shutil.copyfile(WORKLOADS / script, tmp_path / script)
    (tmp_path / "profiling_common.sh").write_text(
        "profiling_load_env() { :; }\nprofiling_load_session() { :; }\n"
        "python3() { echo contacted >> contacted.txt; }\n", encoding="utf-8")
    baseline = tmp_path / f"light-load-baseline-{STAMP}"
    baseline.mkdir()
    (baseline / "baseline-target.env").write_text(
        "BASELINE_DATABASE=wrong-db\nBASELINE_CONTAINER=items\nBASELINE_PARTITION_KEY=id\n",
        encoding="utf-8")
    env = {**os.environ, "PROFILING_SESSION_ID": STAMP, "PROFILING_SESSION_DIR": tmp_path.as_posix(),
           "COSMOS_DATABASE": "db", "COSMOS_CONTAINER": "items", "COSMOS_PARTITION_KEY": "id"}
    result = subprocess.run([bash_executable(), script], cwd=tmp_path, env=env,
                            capture_output=True, text=True, timeout=15)
    assert result.returncode == 2, result.stdout + result.stderr
    assert "saved baseline target differs" in result.stderr
    assert not (tmp_path / "contacted.txt").exists()


@pytest.mark.parametrize("environment, kind, command", [
    ("venvs/perfdrill", None, "maturin develop --release --locked --features test-probes"),
    ("candidate environment", "probe", "maturin develop --release --locked --features test-probes"),
    ("candidate environment", "customer", "maturin develop --release --locked"),
    ("candidate environment", "release", None),
])
def test_build_needs_python_activation_but_not_cosmos_configuration(tmp_path, environment, kind, command):
    config, env, prefix = profiling_config_test_setup(tmp_path)
    env.pop("PROFILING_BUILD_KIND", None)
    if kind:
        env["PROFILING_BUILD_KIND"] = kind
    config.unlink()
    fake_profiling_environment(tmp_path, environment)
    prefix += f'PROFILING_VENV="$HOME/{environment}"\n'
    script = "profiling_build_extension.sh"
    shutil.copyfile(WORKLOADS / script, tmp_path / script)
    (tmp_path / "profiling_common.sh").write_text(
        prefix + '\nprofiling_python_repo() { echo "$PWD"; }\n'
        "git() { printf '%040d\\n' 1; }\n"
        'cargo() { echo "cargo $*" >> "$HOME/build.txt"; }\n'
        'maturin() { echo "maturin $*" >> "$HOME/build.txt"; }\n'
        'python3() { if [[ "$1" == - ]]; then cat >/dev/null; else printf "%040d\\n" 2; fi; }\n',
        encoding="utf-8")
    result = subprocess.run([bash_executable(), script], cwd=tmp_path, env=env,
                            capture_output=True, text=True, timeout=15)
    if command is None:
        assert result.returncode == 2, result.stdout + result.stderr
        assert "PROFILING_BUILD_KIND must be probe or customer" in result.stderr
        assert not (tmp_path / "build.txt").exists()
        return
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Extension ready" in result.stdout
    commands = (tmp_path / "build.txt").read_text().splitlines()
    assert commands[0].startswith("cargo fetch --locked --manifest-path ")
    assert commands[1] == command


@pytest.mark.parametrize("standard,mixed,expected", [
    (("", ""), ("", ""), "lat_probe_db/lat_probe_cont"),
    (("db", "items"), ("", ""), "db/items"),
    (("", ""), ("db", "items"), "db/items"),
    (("db", "items"), ("db", "items"), "db/items"),
    (("db", "items"), ("other", "items"), None),
    (("db", "items"), ("db", "other"), None),
])
def test_mixed_target_resolved_before_defaults(tmp_path, standard, mixed, expected):
    shutil.copyfile(WORKLOADS / "run_mixed.sh", tmp_path / "run_mixed.sh")
    (tmp_path / "perf_secrets.env").write_text("", encoding="utf-8")
    (tmp_path / "perf_drill_defaults.sh").write_text(
        'echo "$COSMOS_DATABASE/$COSMOS_CONTAINER" > target.txt\nexit 0\n', encoding="utf-8",
    )
    env = dict(os.environ, COSMOS_DATABASE=standard[0], COSMOS_CONTAINER=standard[1],
               MIXED_COSMOS_DATABASE=mixed[0], MIXED_COSMOS_CONTAINER=mixed[1])
    result = subprocess.run([bash_executable(), "-c", 'HOME="$PWD" bash ./run_mixed.sh'],
                            cwd=tmp_path, env=env, capture_output=True, text=True, timeout=15)
    if expected is None:
        assert result.returncode == 2 and "conflicts" in result.stderr
        assert not (tmp_path / "target.txt").exists()
    else:
        assert result.returncode == 0, result.stderr
        assert (tmp_path / "target.txt").read_text().strip() == expected


@pytest.mark.parametrize("script", ["run_coldstart.sh", "run_docsize.sh", "run_mixed.sh"])
def test_auxiliary_workloads_use_the_selected_environment(tmp_path, script):
    for name in (script, "profiling_common.sh"):
        shutil.copyfile(WORKLOADS / name, tmp_path / name)
    fake_profiling_environment(tmp_path, "candidate environment")
    (tmp_path / "perf_secrets.env").write_text("", encoding="utf-8")
    (tmp_path / "perf_drill_defaults.sh").write_text(
        "perf_single_operation_shape() { :; }\n"
        "perf_require_positive() { :; }\n"
        'perf_create_log_dir() { printf "%s\\n" "$VIRTUAL_ENV" > selected.txt; return 7; }\n',
        encoding="utf-8",
    )
    command = (
        'export HOME="$PWD"\nexport PROFILING_VENV="$HOME/candidate environment"\n'
        f'bash ./{script} 1\n'
    )
    result = subprocess.run([bash_executable(), "-c", command], cwd=tmp_path,
                            capture_output=True, text=True, timeout=15)
    assert result.returncode == 2, result.stdout + result.stderr
    assert (tmp_path / "selected.txt").read_text().strip().endswith("/candidate environment")


def test_build_finds_common_helpers_after_changing_to_package_directory(tmp_path):
    _, env, _ = profiling_config_test_setup(tmp_path)
    activate = fake_profiling_environment(tmp_path)
    activate.write_text(
        activate.read_text() +
        "git() { printf '%040d\\n' 1; }\n"
        "cargo() { :; }\nmaturin() { :; }\n"
        "python3() {\n"
        ' if [[ "$1" == - ]]; then cat >/dev/null; return 0; fi\n'
        ' if [[ ! -f "$1" ]]; then echo "ERROR: helper not found: $1" >&2; return 2; fi\n'
        ' printf "%s\\n" "$1" >> "$HOME/helper-paths.txt"\n'
        " printf '%040d\\n' 2\n}\n", encoding="utf-8")
    scripts = tmp_path / "package" / "tests" / "workloads"
    scripts.mkdir(parents=True)
    for name in ("profiling_build_extension.sh", "profiling_common.sh", "perf_build_details.py"):
        shutil.copyfile(WORKLOADS / name, scripts / name)
    result = subprocess.run(
        [bash_executable(), "-c",
         'export HOME="$(cd "$TEST_HOME" && pwd)"; bash ./profiling_build_extension.sh'],
        cwd=scripts, env={**env, "TEST_HOME": tmp_path.as_posix()},
        capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Extension ready" in result.stdout
    assert len((tmp_path / "helper-paths.txt").read_text().splitlines()) == 1


def test_profiling_config_accepts_fractional_timeout(tmp_path):
    config, env, prefix = profiling_config_test_setup(tmp_path)
    config.write_text(config.read_text().replace("COSMOS_REQUEST_TIMEOUT=30", "COSMOS_REQUEST_TIMEOUT=1.5"))
    result = subprocess.run([bash_executable(), "-c", prefix + "profiling_load_config"],
                            cwd=tmp_path, env=env, capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("rate", ["250", "333"])
def test_credentials_file_cannot_replace_experiment_configuration(tmp_path, rate):
    _, env, prefix = profiling_config_test_setup(tmp_path)
    fake_profiling_environment(tmp_path)
    (tmp_path / "perf_secrets.env").write_text(
        "export COSMOS_KEY=synthetic-test-key\nexport RESULTS_COSMOS_KEY=synthetic-results-key\n"
        f"export WORKLOAD_ARRIVAL_RATE={rate}\n", encoding="utf-8")
    result = subprocess.run(
        [bash_executable(), "-c", prefix + 'stat() { echo 600; }\nprofiling_load_env'],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=15)
    assert (result.returncode == 0) == (rate == "250"), result.stdout + result.stderr
    if rate != "250":
        assert "inherited WORKLOAD_ARRIVAL_RATE conflicts" in result.stderr


@pytest.mark.parametrize("force_seed", [False, True])
@pytest.mark.parametrize("readback_rc", [0, 1, 3, 4, 5])
def test_seed_requires_full_readback(tmp_path, force_seed, readback_rc):
    script = "profiling_prepare_test_items.sh"
    shutil.copyfile(WORKLOADS / script, tmp_path / script)
    (tmp_path / "profiling_check_target.sh").write_text("exit 0\n", encoding="utf-8")
    (tmp_path / "profiling_common.sh").write_text(
        "profiling_load_env() { :; }\n"
        "profiling_confirm_target() { :; }\n"
        "checks=0\n"
        "python3() {\n"
        "  if [[ \"$1\" == initial-setup.py ]]; then echo seeded >> calls.txt; return 0; fi\n"
        "  checks=$((checks+1)); echo checked >> calls.txt; cat >/dev/null\n"
        "  if [[ \"$checks\" == 1 && \"$PROFILING_FORCE_SEED\" != 1 ]]; then return 4; fi\n"
        "  return \"$READBACK_RC\"\n"
        "}\n",
        encoding="utf-8",
    )
    env = {**os.environ, "COSMOS_DATABASE": "db", "COSMOS_CONTAINER": "items",
           "COSMOS_MAX_ITEM_INDEX": "2", "READBACK_RC": str(readback_rc),
           "PROFILING_FORCE_SEED": "1" if force_seed else "0"}
    result = subprocess.run([bash_executable(), script], cwd=tmp_path, env=env,
                            capture_output=True, text=True, timeout=15)
    assert (result.returncode == 0) == (readback_rc == 0), result.stdout + result.stderr
    assert (tmp_path / "calls.txt").read_text().splitlines() == (
        ["seeded", "checked"] if force_seed else ["checked", "seeded", "checked"])


@pytest.mark.parametrize("check_rc", [0, 1, 3, 5])
def test_seed_does_not_write_when_probe_passes_or_crashes(tmp_path, check_rc):
    script = "profiling_prepare_test_items.sh"
    shutil.copyfile(WORKLOADS / script, tmp_path / script)
    (tmp_path / "profiling_check_target.sh").write_text("exit 0\n", encoding="utf-8")
    (tmp_path / "profiling_common.sh").write_text(
        "profiling_load_env() { :; }\n"
        "profiling_confirm_target() { :; }\n"
        "python3() {\n"
        "  if [[ \"$1\" == initial-setup.py ]]; then echo seeded >> calls.txt; return 0; fi\n"
        "  echo checked >> calls.txt; cat >/dev/null; return \"$CHECK_RC\"\n"
        "}\n",
        encoding="utf-8",
    )
    env = {**os.environ, "COSMOS_DATABASE": "db", "COSMOS_CONTAINER": "items",
           "COSMOS_MAX_ITEM_INDEX": "2", "CHECK_RC": str(check_rc), "PROFILING_FORCE_SEED": "0"}
    result = subprocess.run([bash_executable(), script], cwd=tmp_path, env=env,
                            capture_output=True, text=True, timeout=15)
    assert (result.returncode == 0) == (check_rc == 0), result.stdout + result.stderr
    assert (tmp_path / "calls.txt").read_text().splitlines() == ["checked"]
    if check_rc == 5:
        assert "PROFILING_FORCE_SEED=1" in result.stderr


def _run_seed_probe(monkeypatch, client_factory, partition, max_index):
    import azure.cosmos as sdk

    monkeypatch.setattr(sdk, "CosmosClient", client_factory)
    for name, value in {"URI": "https://test.invalid", "KEY": "synthetic-key",
                        "DATABASE": "db", "CONTAINER": "items", "PARTITION_KEY": partition,
                        "MAX_ITEM_INDEX": str(max_index)}.items():
        monkeypatch.setenv("COSMOS_" + name, value)
    with pytest.raises(SystemExit) as exc:
        exec(compile(embedded_python("profiling_prepare_test_items.sh"), "data-probe", "exec"), {})
    return exc.value.code


@pytest.mark.parametrize("profile,prefix", [("default", "test"), ("orders", "order"), ("large", "test")])
@pytest.mark.parametrize("outcome,expected_rc", [("present", 0), ("missing", 4), ("permission", 3)])
def test_data_probe_distinguishes_missing_items_from_failure(modules, monkeypatch, outcome, expected_rc, profile, prefix):
    from azure.cosmos.exceptions import CosmosHttpResponseError, CosmosResourceNotFoundError

    monkeypatch.setattr(modules["workload_utils"], "WORKLOAD_DOC_PROFILE", profile)
    calls = []
    closed = []

    class Client:
        def __init__(self, uri, key, **kwargs):
            assert kwargs == {}

        def get_database_client(self, database):
            return self

        def get_container_client(self, container):
            return self

        def read_item(self, item_id, partition_key):
            assert partition_key == item_id
            calls.append(item_id)
            if item_id == f"{prefix}-1":
                if outcome == "missing":
                    raise CosmosResourceNotFoundError(status_code=404, message="missing item")
                if outcome == "permission":
                    raise CosmosHttpResponseError(status_code=403, message="forbidden")
            return {**modules["workload_utils"].create_seed_item(len(calls) - 1), "_etag": "etag", "_ts": 123}

        def close(self):
            closed.append(True)

    assert _run_seed_probe(monkeypatch, Client, "id", 2) == expected_rc
    assert calls == [f"{prefix}-{i}" for i in range(2 if outcome == "permission" else 3)]
    assert closed == [True]


@pytest.mark.parametrize("stored,requested", [("default", "large"), ("large", "default"), ("default", "nested")])
@pytest.mark.parametrize("partition", ["id", "pk"])
def test_seed_profile_mismatch_blocks_repair_even_after_missing_item(
    modules, monkeypatch, stored, requested, partition
):
    """One item is missing and the next has the wrong document profile. The check reports
    the mismatch, not the missing item, so the script stops instead of overwriting
    the existing data.
    """
    from azure.cosmos.exceptions import CosmosResourceNotFoundError

    utils = modules["workload_utils"]
    monkeypatch.setattr(utils, "WORKLOAD_DOC_PROFILE", stored)
    item = utils.create_seed_item(1)
    monkeypatch.setattr(utils, "WORKLOAD_DOC_PROFILE", requested)
    client = Mock()
    container = client.get_database_client.return_value.get_container_client.return_value
    container.read_item.side_effect = [CosmosResourceNotFoundError(status_code=404, message="missing"), item]
    assert _run_seed_probe(monkeypatch, lambda *_: client, partition, 1) == 5
    container.read_item.assert_called_with(item["id"], partition_key=item[partition])
    client.close.assert_called_once()


def test_nested_accepts_large_seed_but_not_truncated_payloads(modules, monkeypatch):
    """The nested and large profiles create the same kind of document, so either accepts
    the other's items. An item with a shortened description or an empty history is
    rejected because it would make the measured document smaller.
    """
    utils = modules["workload_utils"]
    monkeypatch.setattr(utils, "WORKLOAD_DOC_PROFILE", "large")
    item = utils.create_seed_item(0)
    monkeypatch.setattr(utils, "WORKLOAD_DOC_PROFILE", "nested")
    assert utils.matches_seed_profile(item, 0)
    assert not utils.matches_seed_profile({**item, "description": "short"}, 0)
    assert not utils.matches_seed_profile({**item, "history": []}, 0)


@pytest.mark.parametrize("verdict,python_rc,tee_rc,expected", [
    ("TRANSPORT VERDICT: gateway_v2 -- stubbed evidence", 0, 0, 0),
    ("TRANSPORT VERDICT: gateway -- stubbed evidence", 1, 0, 1),
    ("TRANSPORT VERDICT: invalid sample -- stubbed failure", 2, 0, 2),
    ("TRANSPORT VERDICT: gateway_v2 -- stubbed evidence", 1, 0, 2),
    ("TRANSPORT VERDICT: gateway_v2 -- stubbed evidence", 0, 3, 2),
    ("interpreter crashed before a verdict", 1, 0, 2),
])
def test_driver_transport_check_validates_exit_and_evidence(tmp_path, verdict, python_rc, tee_rc, expected):
    script = "profiling_check_driver_transport.sh"
    shutil.copyfile(WORKLOADS / script, tmp_path / script)
    (tmp_path / "profiling_common.sh").write_text(
        "profiling_load_env() { return 0; }\n"
        "profiling_load_session() { return 0; }\n"
        "python3() { "
        "printf '%s\\n' \"$TRANSPORT_TEXT\"; return \"$PYTHON_RC\"; }\n"
        "tee() { cat > \"$1\"; return \"$TEE_RC\"; }\n",
        encoding="utf-8",
    )
    env = {**os.environ, "PROFILING_SESSION_DIR": tmp_path.as_posix(), "PROFILING_SESSION_ID": STAMP,
           "COSMOS_URI": "https://example.invalid", "COSMOS_DATABASE": "db", "COSMOS_CONTAINER": "container",
           "COSMOS_PARTITION_KEY": "id", "TRANSPORT_TEXT": verdict,
           "PYTHON_RC": str(python_rc), "TEE_RC": str(tee_rc)}
    result = subprocess.run([bash_executable(), script], cwd=tmp_path, env=env,
                            capture_output=True, text=True, timeout=15)
    assert result.returncode == expected, result.stdout + result.stderr


@pytest.mark.parametrize("scenario,expected_rc", [
    ("gateway_v2", 0), ("gateway", 1), ("mixed", 2), ("missing", 2),
    ("no_item_client", 2), ("no_counters", 2), ("read_failure", 2), ("no_binding_entry", 2), ("no_requests", 2),
])
@pytest.mark.usefixtures("workload_path")
def test_driver_transport_check_requires_binding_read_evidence(monkeypatch, capsys, scenario, expected_rc):
    from types import SimpleNamespace
    import azure.cosmos as sdk
    import azure.cosmos.aio as async_sdk
    from azure.cosmos._backend.item_client import ItemOperationClient

    calls = []
    counters = [0, 0, 0]
    diagnostics = {
        "gateway": "transports=[metadata/gateway,data_plane/gateway]",
        "mixed": "transports=[data_plane/gateway,data_plane/gateway_v2]",
        "missing": "transports=[metadata/gateway]",
    }.get(scenario, "transports=[metadata/gateway,data_plane/gateway_v2]")
    class ItemClient:
        async def _send_raw_async(self, *args, feed_state=None, **options):
            return 200, 0, {"x-ms-request-charge": "1"}, b"{}", (1, diagnostics)

    # Only the class name is checked, so the fake takes the real item-operation client's name.
    ItemClient.__name__ = ItemOperationClient.__name__

    class Client:
        def __init__(self, uri, key, **kwargs):
            assert (uri, key) == ("https://test.invalid", "synthetic-key")
            assert kwargs == {"preferred_locations": ["West US 2"]}
            self.client_connection = SimpleNamespace(item_client=None if scenario == "no_item_client" else ItemClient())

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            calls.append("closed")

        def get_database_client(self, name):
            assert name == "db"
            return self

        def get_container_client(self, name):
            assert name == "items"
            return self

        async def read_item(self, *, item, partition_key):
            assert (item, partition_key) == ("test-42", "test-42")
            calls.append("read")
            if scenario == "read_failure":
                raise RuntimeError("synthetic read failure")
            counters[0] += 0 if scenario == "no_binding_entry" else 1
            counters[1] += 0 if scenario == "no_requests" else 1
            await self.client_connection.item_client._send_raw_async("connection", "prepared", None, None)
            return {"id": item}

    monkeypatch.setattr(async_sdk, "CosmosClient", Client)
    monkeypatch.setattr(sdk, "_rust", SimpleNamespace() if scenario == "no_counters" else SimpleNamespace(
        _debug_operation_count=lambda: counters[0],
        _debug_attempt_count=lambda: counters[1],
        _debug_retry_count=lambda: counters[2],
    ), raising=False)
    for name, value in {"COSMOS_URI": "https://test.invalid", "COSMOS_KEY": "synthetic-key",
                        "COSMOS_DATABASE": "db", "COSMOS_CONTAINER": "items",
                        "COSMOS_PARTITION_KEY": "id", "COSMOS_PREFERRED_LOCATIONS": "West US 2",
                        "PROFILING_CHECK_ITEM_ID": "test-42"}.items():
        monkeypatch.setenv(name, value)
    with pytest.raises(SystemExit) as exc:
        exec(compile(embedded_python("profiling_check_driver_transport.sh"), "driver-transport-check", "exec"), {})
    assert exc.value.code == expected_rc
    assert calls == (["closed"] if scenario in {"no_item_client", "no_counters"} else ["read", "closed"])
    expected_verdict = scenario if scenario in {"gateway", "gateway_v2"} else "invalid sample"
    assert f"TRANSPORT VERDICT: {expected_verdict} --" in capsys.readouterr().out


def test_throughput_launcher_keeps_earlier_child_failure(tmp_path):
    script = "run_throughput_sweep.sh"
    shutil.copyfile(WORKLOADS / script, tmp_path / script)
    (tmp_path / "perf_drill_defaults.sh").write_text(
        "export COSMOS_DATABASE=scale_db COSMOS_CONTAINER=scale_cont PERF_REPORT_INTERVAL=300\n"
        "perf_single_operation_shape() { :; }\n"
        "perf_create_log_dir() { mkdir -p \"$1\"; }\n"
        "perf_require_positive() { :; }\n"
        "write_run_manifest() { :; }\n"
        "perf_check_run() { :; }\n"
        "python3() { :; }\n"
        "calls=0\n"
        "timeout() { calls=$((calls+1)); echo \"$calls\" > calls.txt; "
        "if [[ \"$calls\" == 1 ]]; then return 17; fi; return 0; }\n",
        encoding="utf-8",
    )
    result = subprocess.run([bash_executable(), script, "1", "read"], cwd=tmp_path,
                            env={**os.environ, "CONCURRENCY_LEVELS": "1 2"},
                            capture_output=True, text=True, timeout=15)
    assert (tmp_path / "calls.txt").read_text().strip() == "2"
    assert result.returncode == 1, result.stdout + result.stderr


def test_duplicate_processes_cannot_reuse_one_workload_id(modules):
    row = measurement(modules)
    second = {**row, "process_id": "process-2", "interval_id": "process-2-1"}
    ok, lines = modules["perf_validate"].check_completion(
        Rows([row, second, completion(row), completion(second)]), "baseline-", STAMP, [row["workload_id"]])
    assert not ok and any("reused" in line for line in lines)


def test_wrong_python_sdk_checkout_is_rejected(modules, monkeypatch, tmp_path):
    import azure.cosmos as sdk
    build_details = importlib.import_module("perf_build_details")
    monkeypatch.setattr(sdk, "__file__", str(tmp_path / "__init__.py"))
    with pytest.raises(ValueError, match="outside the selected checkout"):
        build_details.extension_details()


@pytest.mark.parametrize("overrides, error", [
    ({"COSMOS_URI": ""}, "COSMOS_URI"),
    ({"COSMOS_THROUGHPUT": ""}, "COSMOS_THROUGHPUT"),
    ({"COSMOS_THROUGHPUT": "0"}, "COSMOS_THROUGHPUT"),
    ({"RESULTS_COSMOS_URI": "https://results.invalid"}, "RESULTS_COSMOS_KEY"),
])
def test_workload_defaults_require_explicit_targets(overrides, error):
    result = subprocess.run(
        [bash_executable(), "-c", 'source "$1"', "test", (WORKLOADS / "perf_drill_defaults.sh").as_posix()],
        env={**os.environ, "COSMOS_URI": "https://test.invalid", "COSMOS_KEY": "offline-placeholder",
             "COSMOS_THROUGHPUT": "400", "RESULTS_COSMOS_KEY": "", "RESULTS_COSMOS_URI": "", **overrides},
        capture_output=True, text=True, timeout=15,
    )
    assert result.returncode != 0 and error in result.stderr


def test_existing_run_directory_is_not_reused(tmp_path):
    target = tmp_path / "run"
    target.mkdir()
    marker = target / "evidence.txt"
    marker.write_text("preserve")
    result = subprocess.run(
        [bash_executable(), "-c", 'source "$1" || exit 99; perf_create_log_dir "$2"', "test",
         (WORKLOADS / "perf_drill_defaults.sh").as_posix(), target.as_posix()],
        env={**os.environ, "COSMOS_KEY": "synthetic-offline-key", "COSMOS_URI": "https://test.invalid",
             "COSMOS_THROUGHPUT": "400", "RESULTS_COSMOS_URI": "", "RESULTS_COSMOS_KEY": ""},
        capture_output=True, text=True, timeout=15,
    )
    assert result.returncode not in (0, 99) and marker.read_text() == "preserve"


@pytest.mark.parametrize("name,prefix,middle", [
    ("latency_report", "baseline-", "read-driver"),
    ("mixed_report", "mixed-", "blend-driver"),
    ("coldstart_report", "cold-", "read-driver-r1"),
    ("scale_verdict", "sweep-", "read-driver-c1"),
    ("scaleout_report", "scaleout-", "read-driver-c1-N1-r1-p1"),
    ("leak_verdict", "leak-", "read-driver"),
])
def test_report_cli_accepts_valid_measurement_population(modules, monkeypatch, name, prefix, middle):
    module = importlib.import_module(name)
    rows = [measurement(
        modules, workload_id=f"{prefix}{middle}-{STAMP}", interval_id=f"process-1-{i}", interval_number=i,
        elapsed_seconds=600 + i * 60, memory_bytes=100_000_000, system_cpu_percent=10,
        ru_sum=2, ru_count=2, cold_first_ms=1, cold_first_n_ms=[1, 2],
    ) for i in range(1, 4)]
    rows.append(completion(rows[0], config_backend="driver", interval_count=3, summary_count=3, total_count=6))
    monkeypatch.setattr(module, "_connect", lambda: Rows(rows))
    monkeypatch.setattr(sys, "argv", [name, "--prefix", prefix, "--stamp", STAMP])
    with pytest.raises(SystemExit) as result:
        module.main()
    assert result.value.code == 0


@pytest.mark.parametrize("name,prefix,middle", [
    ("scale_verdict", "sweep-", "read-driver-c1"),
    ("scaleout_report", "scaleout-", "read-driver-c1-N1-r1-p1"),
    ("leak_verdict", "leak-", "read-driver"),
])
def test_verdict_cli_refuses_rows_from_different_builds(modules, monkeypatch, name, prefix, middle):
    module = importlib.import_module(name)
    rows = [measurement(
        modules, workload_id=f"{prefix}{middle}-{STAMP}", interval_id=f"process-1-{i}", interval_number=i,
        elapsed_seconds=600 + i * 60, memory_bytes=100_000_000, system_cpu_percent=10,
        ru_sum=2, ru_count=2, binding_build_kind="probe",
    ) for i in range(1, 4)]
    rows[-1] = {**rows[-1], "binding_build_kind": "customer",
                "binding_calls": -1, "attempt_calls": -1, "retry_calls": -1}
    monkeypatch.setattr(module, "_connect", lambda: Rows(rows))
    monkeypatch.setattr(sys, "argv", [name, "--prefix", prefix, "--stamp", STAMP])
    with pytest.raises(ValueError, match="different binding builds"):
        module.main()


def test_quality_check_refuses_rows_from_different_builds(modules):
    first = measurement(modules, workload_id=f"baseline-read-driver-{STAMP}", binding_build_kind="probe")
    second = {**first, "binding_build_kind": "customer", "interval_id": "process-1-2",
              "interval_number": 2, "elapsed_seconds": 120,
              "binding_calls": -1, "attempt_calls": -1, "retry_calls": -1}
    ok, lines = modules["perf_validate"].check_quality(Rows([first, second]), "baseline-", STAMP)
    assert not ok and "different binding builds" in lines[0]
    ok, lines = modules["perf_validate"].check_quality(Rows([first]), "baseline-", STAMP)
    assert ok and "'driver': 'probe'" in lines[0]


def test_read_preparation_does_not_generate_write_body(modules, monkeypatch):
    utils = modules["workload_utils"]
    monkeypatch.setattr(utils, "create_random_item", lambda: pytest.fail("Read generated a write body"))
    keys = utils.get_existing_random_keys()
    assert set(keys) == {"id", "pk"}


@pytest.mark.parametrize("index", [0, 204, 999])
def test_order_seed_and_selection_use_matching_identities(modules, monkeypatch, index):
    utils = modules["workload_utils"]
    monkeypatch.setattr(utils, "WORKLOAD_DOC_PROFILE", "orders")
    monkeypatch.setattr(utils, "MAX_ITEM_INDEX", 999)
    monkeypatch.setattr(utils.random, "randint", lambda low, high: index if high == 999 else 3)
    body = utils.create_seed_item(index)
    assert body == {
        "id": f"order-{index}", "customerId": f"customer-{index}",
        "countryCode": "US", "quantity": 2, "status": "Pending",
    }
    assert utils.get_existing_random_keys() == {
        "id": body["id"], "customerId": body["customerId"],
    }
    replacement = utils.get_existing_random_item()
    assert replacement == {**body, "quantity": 3}


def test_order_random_items_have_fresh_matching_identities(modules, monkeypatch):
    utils = modules["workload_utils"]
    monkeypatch.setattr(utils, "WORKLOAD_DOC_PROFILE", "orders")
    first, second = utils.create_random_item(), utils.create_random_item()
    assert first["id"] != second["id"]
    for item in (first, second):
        assert item["id"].removeprefix("order-") == item["customerId"].removeprefix("customer-")
        assert set(item) == {"id", "customerId", "countryCode", "quantity", "status"}
        assert 1 <= item["quantity"] <= 10


@pytest.mark.parametrize("mode", ["sync", "async", "fixed"])
def test_order_patch_changes_quantity(modules, monkeypatch, mode):
    utils = modules["workload_utils"]
    monkeypatch.setattr(utils, "WORKLOAD_DOC_PROFILE", "orders")
    monkeypatch.setattr(utils, "PARTITION_KEY", "id")
    monkeypatch.setattr(utils, "get_existing_random_keys",
                        lambda: {"id": "order-204", "customerId": "customer-204"})
    calls = []

    class Container:
        def patch_item(self, item_id, partition_key, operations, **kwargs):
            calls.append((item_id, partition_key, operations))
            return {}

    class AsyncContainer:
        async def patch_item(self, *args, **kwargs):
            return Container().patch_item(*args, **kwargs)

    stats = modules["perf_stats"].Stats()
    if mode == "sync":
        utils.patch_item(Container(), [], 1, stats)
    elif mode == "async":
        asyncio.run(utils.patch_item_concurrently(AsyncContainer(), [], 1, stats))
    else:
        _, call, args, kwargs = utils._build_fixed_rate_call(Container(), "patch", {})
        call(*args, **kwargs)
    assert len(calls) == 1
    item_id, partition_key, operations = calls[0]
    assert item_id == partition_key == "order-204"
    assert operations[0]["op"] == "set" and operations[0]["path"] == "/quantity"
    assert 1 <= operations[0]["value"] <= 10


@pytest.mark.parametrize("value", [None, "0", "-1", "invalid"])
def test_setup_rejects_missing_or_invalid_throughput_before_connecting(modules, monkeypatch, value):
    config = importlib.import_module("workload_configs")
    monkeypatch.setattr(config, "COSMOS_URI", "https://test.invalid")
    monkeypatch.setattr(config, "COSMOS_KEY", "offline-placeholder")
    if value is None:
        monkeypatch.delenv("COSMOS_THROUGHPUT", raising=False)
    else:
        monkeypatch.setenv("COSMOS_THROUGHPUT", value)
    setup = runpy.run_path(str(WORKLOADS / "initial-setup.py"))
    with pytest.raises(ValueError, match="COSMOS_THROUGHPUT"):
        asyncio.run(setup["run_workload"]("offline"))


def test_order_seed_prepares_exact_range(modules, monkeypatch):
    utils = modules["workload_utils"]
    monkeypatch.setattr(utils, "WORKLOAD_DOC_PROFILE", "orders")
    setup = runpy.run_path(str(WORKLOADS / "initial-setup.py"))
    saved = {}

    class Container:
        async def upsert_item(self, body):
            assert body["id"] not in saved
            saved[body["id"]] = body
            return body

    asyncio.run(setup["write_item_concurrently_initial"](Container(), 1000))
    assert set(saved) == {f"order-{index}" for index in range(1000)}
    assert all(saved[f"order-{index}"] == utils.create_seed_item(index) for index in range(1000))


@pytest.mark.parametrize("profile", ["default", "large", "nested", "orders"])
def test_workload_seed_and_query_match_profile(modules, monkeypatch, profile):
    utils = modules["workload_utils"]
    monkeypatch.setattr(utils, "WORKLOAD_DOC_PROFILE", profile)
    monkeypatch.setattr(utils, "PARTITION_KEY", "id")
    body = utils.create_seed_item(204)
    field = "customerId" if profile == "orders" else "pk"
    prefix = "order" if profile == "orders" else "test"
    assert body["id"] == f"{prefix}-204"
    query = utils._query_item_args(body)
    assert query["partition_key"] == body["id"]
    assert query["query"] == f"SELECT * FROM c where c.id=@id and c.{field}=@{field}"
    assert query["parameters"] == [
        {"name": "@id", "value": body["id"]}, {"name": f"@{field}", "value": body[field]},
    ]
    if profile != "orders":
        assert body["pk"] == "pk-204" and "value" in body
        assert ("details" in body) == (profile in ("large", "nested"))


@pytest.mark.parametrize("partition_key", ["id", "pk"])
def test_order_config_requires_id_partition_key(modules, monkeypatch, partition_key):
    monkeypatch.setenv("WORKLOAD_DOC_PROFILE", "orders")
    monkeypatch.setenv("COSMOS_PARTITION_KEY", partition_key)
    if partition_key == "pk":
        with pytest.raises(ValueError, match="orders workload requires"):
            runpy.run_path(str(WORKLOADS / "workload_configs.py"))
    else:
        assert runpy.run_path(str(WORKLOADS / "workload_configs.py"))["WORKLOAD_DOC_PROFILE"] == "orders"


@pytest.fixture
def order_restoration(modules, monkeypatch):
    utils = modules["workload_utils"]
    monkeypatch.setattr(utils, "WORKLOAD_DOC_PROFILE", "orders")
    monkeypatch.setattr(utils, "PARTITION_KEY", "id")
    monkeypatch.setattr(utils, "WORKLOAD_ITEM_NAMESPACE", "a" * 32)
    restoration = importlib.import_module("profiling_restore_orders")
    manifest = {
        "target": restoration.target("https://test.invalid/", "db", "items"),
        "max_item_index": 2, "profile": "orders", "partition_key": "/id", "namespace": "a" * 32,
    }
    return utils, restoration, manifest


class RestorationContainer:
    def __init__(self, items, *, failure=None):
        self.items = {item["id"]: dict(item) for item in items}
        self.writes = []
        self.scans = 0
        self.failure = failure
        self.properties = {"partitionKey": {"paths": ["/id"]}}

    def read(self):
        return self.properties

    def query_items(self, *args, **kwargs):
        self.scans += 1
        if self.failure == "scan":
            raise RuntimeError("inventory unavailable")
        rows = [dict(item) for item in self.items.values()]
        if self.scans == 2 and self.failure == "body":
            rows[0]["quantity"] = 99
        if self.scans == 2 and self.failure == "identity":
            rows[0]["id"] = "foreign"
        return rows

    def delete_item(self, item_id, *, partition_key, etag, match_condition):
        from azure.core import MatchConditions
        assert partition_key == item_id
        assert etag == self.items[item_id]["_etag"]
        assert match_condition == MatchConditions.IfNotModified
        if self.failure == "delete":
            raise RuntimeError("conditional delete failed")
        self.writes.append(("delete", item_id))
        del self.items[item_id]

    def upsert_item(self, body):
        if self.failure == "upsert":
            raise RuntimeError("upsert failed")
        self.writes.append(("upsert", body["id"]))
        self.items[body["id"]] = {**body, "_etag": "new"}


def test_order_restoration_repairs_bodies_missing_orders_and_owned_extras(order_restoration):
    utils, restoration, manifest = order_restoration
    extra = {**utils.create_random_item(), "_etag": "original"}
    container = RestorationContainer([
        {**utils.create_seed_item(0), "quantity": 7, "unexpected_field": True},
        utils.create_seed_item(2), extra,
    ])
    result = restoration.restore_orders(container, manifest)
    assert result == {"status": "verified", "restored_orders": 3, "removed_owned_items": 1}
    assert container.writes[0] == ("delete", extra["id"])
    assert container.items == {
        f"order-{index}": {**utils.create_seed_item(index), "_etag": "new"} for index in range(3)
    }
    assert restoration.restore_orders(container, manifest)["removed_owned_items"] == 0


@pytest.mark.parametrize("unexpected", [
    "customer-data", "order-3", "order-00", "order-" + "b" * 32 + "-12345678-1234-1234-1234-123456789012",
    "order-" + "a" * 32 + "-not-a-uuid",
])
def test_order_restoration_refuses_unknown_items_before_any_write(order_restoration, unexpected):
    utils, restoration, manifest = order_restoration
    owned = {**utils.create_random_item(), "_etag": "old"}
    container = RestorationContainer([owned, {"id": unexpected}])
    with pytest.raises(ValueError, match="Unexpected item"):
        restoration.restore_orders(container, manifest)
    assert not container.writes


@pytest.mark.parametrize("field,value", [("customerId", "other"), ("_etag", None)])
def test_order_restoration_requires_matching_identity_and_etag(order_restoration, field, value):
    utils, restoration, manifest = order_restoration
    item = {**utils.create_random_item(), "_etag": "old", field: value}
    container = RestorationContainer([item])
    with pytest.raises(ValueError, match="safely identify"):
        restoration.restore_orders(container, manifest)
    assert not container.writes


@pytest.mark.parametrize("failure", ["scan", "delete", "upsert", "body", "identity"])
def test_order_restoration_surfaces_failures(order_restoration, failure):
    utils, restoration, manifest = order_restoration
    container = RestorationContainer([{**utils.create_random_item(), "_etag": "old"}], failure=failure)
    with pytest.raises((RuntimeError, ValueError)):
        restoration.restore_orders(container, manifest)
    if failure in {"scan", "delete"}:
        assert not container.writes


@pytest.mark.parametrize("properties", [
    {"partitionKey": {"paths": ["/pk"]}},
    {"partitionKey": {"paths": ["/id"]}, "defaultTtl": 60},
])
def test_order_restoration_validates_actual_container_before_writes(order_restoration, properties):
    _, restoration, manifest = order_restoration
    container = RestorationContainer([])
    container.properties = properties
    with pytest.raises(ValueError):
        restoration.restore_orders(container, manifest)
    assert not container.writes and not container.scans


def test_order_restoration_target_and_manifest_guards(order_restoration, tmp_path):
    _, restoration, manifest = order_restoration
    env = {
        "COSMOS_URI": "https://test.invalid/", "COSMOS_DATABASE": "db", "COSMOS_CONTAINER": "items",
        "COSMOS_PARTITION_KEY": "id", "COSMOS_MAX_ITEM_INDEX": "2", "WORKLOAD_DOC_PROFILE": "orders",
        "RESULTS_COSMOS_URI": "https://test.invalid:443",
        "RESULTS_COSMOS_DATABASE": "results", "RESULTS_COSMOS_CONTAINER": "measurements",
    }
    confirmation = ("https://test.invalid:443", "db", "items")
    config = restoration.restoration_config(env, confirmation)
    path = tmp_path / "restoration.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    assert restoration.load_manifest(path, config) == manifest
    with pytest.raises(ValueError, match="Confirmed target"):
        restoration.restoration_config(env, ("https://wrong.invalid/", "db", "items"))
    with pytest.raises(ValueError, match="results container"):
        restoration.restoration_config(
            {**env, "RESULTS_COSMOS_DATABASE": "db", "RESULTS_COSMOS_CONTAINER": "items"}, confirmation,
        )
    for field in env:
        missing = dict(env)
        missing.pop(field)
        with pytest.raises(ValueError, match="requires explicit"):
            restoration.restoration_config(missing, confirmation)
    for field, changed in (("namespace", ".*"), ("max_item_index", 3), ("target", {})):
        path.write_text(json.dumps({**manifest, field: changed}), encoding="utf-8")
        with pytest.raises(ValueError):
            restoration.load_manifest(path, config)


def test_order_namespace_affects_only_fresh_identities(order_restoration, monkeypatch):
    utils, _, manifest = order_restoration
    monkeypatch.setattr(utils, "MAX_ITEM_INDEX", 2)
    for body in (utils.create_random_item(), utils.create_random_item()):
        assert body["id"].startswith(f"order-{manifest['namespace']}-")
        assert body["customerId"] == "customer-" + body["id"].removeprefix("order-")
    assert utils.create_seed_item(0)["id"] == "order-0"
    assert utils.get_existing_random_item()["id"] in {"order-0", "order-1", "order-2"}
    monkeypatch.setattr(utils.random, "random", lambda: 0)
    assert utils._get_upsert_item()["id"].startswith(f"order-{manifest['namespace']}-")
    monkeypatch.setattr(utils.random, "random", lambda: 0.5)
    assert utils._get_upsert_item()["id"] in {"order-0", "order-1", "order-2"}
    monkeypatch.setattr(utils, "WORKLOAD_ITEM_NAMESPACE", "")
    assert len(utils.create_random_item()["id"]) == len("order-") + 36


def test_order_restoration_cli_initializes_once_and_uses_only_workload_target(
    order_restoration, monkeypatch, tmp_path, capsys,
):
    _, restoration, _ = order_restoration
    env = {
        "COSMOS_URI": "https://test.invalid/", "COSMOS_DATABASE": "db", "COSMOS_CONTAINER": "items",
        "COSMOS_PARTITION_KEY": "id", "COSMOS_MAX_ITEM_INDEX": "2", "WORKLOAD_DOC_PROFILE": "orders",
        "RESULTS_COSMOS_URI": "https://test.invalid/",
        "RESULTS_COSMOS_DATABASE": "results", "RESULTS_COSMOS_CONTAINER": "measurements",
        "COSMOS_KEY": "offline-placeholder",
    }
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("WORKLOAD_ITEM_NAMESPACE", raising=False)
    path = tmp_path / "restoration.json"
    args = ["restore", "--manifest", str(path), "--confirm-target", env["COSMOS_URI"], "db", "items"]
    import azure.cosmos
    calls = []
    container = RestorationContainer([])

    class Client:
        def __init__(self, uri, key, **kwargs):
            calls.append((uri, key, kwargs))

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def get_database_client(self, database):
            assert database == "db"
            return self

        def get_container_client(self, name):
            assert name == "items"
            return container

    monkeypatch.setattr(azure.cosmos, "CosmosClient", Client)
    monkeypatch.setattr(sys, "argv", [*args, "--initialize"])
    restoration.main()
    saved = path.read_text(encoding="utf-8")
    assert not calls and "offline-placeholder" not in saved
    assert capsys.readouterr().out.strip() == json.loads(saved)["namespace"]
    with pytest.raises(FileExistsError):
        restoration.main()
    assert path.read_text(encoding="utf-8") == saved
    monkeypatch.setattr(sys, "argv", args)
    restoration.main()
    assert calls == [(env["COSMOS_URI"], "offline-placeholder", {})]
    assert json.loads(capsys.readouterr().out)["restored_orders"] == 3


@pytest.mark.parametrize("namespace,profile", [("bad-prefix", "orders"), ("a" * 32, "default")])
def test_order_namespace_config_rejects_invalid_scope(modules, monkeypatch, namespace, profile):
    monkeypatch.setenv("WORKLOAD_ITEM_NAMESPACE", namespace)
    monkeypatch.setenv("WORKLOAD_DOC_PROFILE", profile)
    monkeypatch.setenv("COSMOS_PARTITION_KEY", "id")
    with pytest.raises(ValueError, match="WORKLOAD_ITEM_NAMESPACE"):
        runpy.run_path(str(WORKLOADS / "workload_configs.py"))


@pytest.mark.parametrize("restore,fail_restore,fail_sequence", [
    (True, 0, False), (True, 1, False), (True, 2, False),
    (True, 13, False), (True, 0, True), (False, 0, False),
])
def test_latency_matrix_restores_outside_sequences_and_stops_on_failure(
    tmp_path, restore, fail_restore, fail_sequence,
):
    script = "run_latency_matrix.sh"
    shutil.copyfile(WORKLOADS / script, tmp_path / script)
    (tmp_path / "perf_drill_defaults.sh").write_text(
        'perf_single_operation_shape() { :; }\n'
        'perf_require_positive() { :; }\n'
        'perf_create_log_dir() { mkdir -p "$1"; }\n'
        'write_run_manifest() { :; }\n'
        'perf_check_run() { echo gate >> calls.txt; }\n'
        'python3() {\n'
        '  [[ "$WORKLOAD_OPERATIONS" == read && "$WORKLOAD_ARRIVAL_RATE" == 0 ]] || return 2\n'
        '  if [[ "$2" == --initialize ]]; then echo initialize >> calls.txt; printf "%032d\\n" 1; return; fi\n'
        '  echo restore >> calls.txt\n'
        '  local count; count=$(grep -c "^restore$" calls.txt)\n'
        '  [[ "$count" != "$FAIL_RESTORE" ]]\n'
        '}\n'
        'timeout() {\n'
        '  echo "sequence:$WORKLOAD_OPERATIONS:$PERF_WORKLOAD_ID:${WORKLOAD_ITEM_NAMESPACE:-}" >> calls.txt\n'
        '  [[ "$FAIL_SEQUENCE" != true ]]\n'
        '}\n',
        encoding="utf-8",
    )
    env = {
        **os.environ, "COSMOS_URI": "https://test.invalid/", "COSMOS_DATABASE": "db",
        "COSMOS_CONTAINER": "items", "COSMOS_PARTITION_KEY": "id", "COSMOS_MAX_ITEM_INDEX": "2",
        "WORKLOAD_DOC_PROFILE": "orders", "WORKLOAD_ARRIVAL_RATE": "10",
        "RESULTS_COSMOS_URI": "https://test.invalid/", "RESULTS_COSMOS_DATABASE": "results",
        "RESULTS_COSMOS_CONTAINER": "measurements", "FAIL_RESTORE": str(fail_restore),
        "FAIL_SEQUENCE": str(fail_sequence).lower(),
    }
    env.pop("WORKLOAD_ITEM_NAMESPACE", None)
    args = ["1", "2"]
    if restore:
        args += ["--restore-orders", "--confirm-target", "https://test.invalid/", "db", "items"]
    result = subprocess.run(
        [bash_executable(), script, *args], cwd=tmp_path, env=env,
        text=True, capture_output=True, timeout=30,
    )
    events = (tmp_path / "calls.txt").read_text(encoding="utf-8").splitlines()
    failed = fail_restore or fail_sequence
    assert (result.returncode != 0) == bool(failed), result.stderr
    sequences = [event for event in events if event.startswith("sequence:")]
    if fail_restore:
        assert len(sequences) == fail_restore - 1
        assert events[-1] == "restore"
    elif fail_sequence:
        assert len(sequences) == 1 and events[-1].startswith("sequence:")
    else:
        assert len(sequences) == 12 and events[-1] == "gate"
        assert all("-driver-" in event for event in sequences)
    if restore:
        for index, event in enumerate(events):
            if event.startswith("sequence:"):
                assert events[index - 1] == "restore"
                assert event.endswith("0" * 31 + "1")
        if not failed:
            assert events[-2] == "restore"
    else:
        assert "restore" not in events and "initialize" not in events


def test_fixed_rate_keeps_lateness_over_five_seconds(modules, monkeypatch):
    utils = modules["workload_utils"]
    monkeypatch.setattr(utils, "WORKLOAD_MIX", {})
    clock_reads = iter([0])
    monkeypatch.setattr(utils.time, "perf_counter_ns", lambda: next(clock_reads, 6_000_000_000))
    stats = modules["perf_stats"].Stats()
    async def run():
        stop = asyncio.Event()
        class Container:
            async def read_item(self, *args, **kwargs):
                stop.set()
                return {}
        await utils.run_fixed_rate(Container(), [], stats, ["read"], 1, 1, stop)
    asyncio.run(run())
    assert stats.first_ms_snapshot()["ReadItem"] == [6000]


def fixed_rate_row(modules, *, delay_ms=20, sdk_ms=5, failed=False, **changes):
    stats = modules["perf_stats"].Stats()
    if failed:
        stats.record_error("ReadItem", "failed", "", 503,
                           delay_before_call_ms=delay_ms, sdk_call_ms=sdk_ms)
    else:
        stats.record("ReadItem", delay_ms + sdk_ms,
                     delay_before_call_ms=delay_ms, sdk_call_ms=sdk_ms)
    summary = stats.drain_all()[0][0]
    return measurement(modules, **{
        **summary, "config_arrival_rate": 250, "duration_kind": "total",
        "config_max_inflight": 10, "interval_duration_seconds": 0.004,
        **changes,
    })


def schedule_record(**changes):
    return {
        "schedule_id": "schedule-1", "rate": 250, "max_inflight": 10,
        "peak_inflight": 1, "scheduled_count": 1, "launched_count": 1,
        "not_launched_count": 0, "limit_wait_count": 0, "limit_wait_ms": 0.0,
        "scheduling_seconds": 0.004, **changes,
    }


@pytest.mark.parametrize("failed", [False, True])
def test_fixed_rate_records_delay_sdk_and_total_per_outcome(modules, monkeypatch, failed):
    utils = modules["workload_utils"]
    times = iter([60_000_000, 65_000_000])
    monkeypatch.setattr(utils.time, "perf_counter_ns", lambda: next(times))
    stats = modules["perf_stats"].Stats()

    async def call(**kwargs):
        if failed:
            raise RuntimeError("injected")
        return {"id": "test-42"}

    result = asyncio.run(utils._fixed_rate_call_async("ReadItem", stats, 40_000_000, call))
    assert result == (None if failed else {"id": "test-42"})
    row = stats.drain_all()[0][0]
    outcome = "failure" if failed else "success"
    assert row["count"] == int(not failed) and row["errors"] == int(failed)
    assert set(row["fixed_rate_timings"]) == {outcome}
    for name, value in (("delay_before_call", 20), ("sdk_call", 5), ("total", 25)):
        series = row["fixed_rate_timings"][outcome][name]
        assert series["count"] == 1 and series["max_observed_ms"] == value
        hist = modules["latency_report"].HdrHistogram.decode(series["hist_b64"])
        assert hist.get_value_at_percentile(99) / 1000 == pytest.approx(value, rel=0.001)
    assert stats.drain_all() == ([], [])


def test_total_histogram_is_not_sum_of_component_percentiles(modules):
    stats = modules["perf_stats"].Stats()
    stats.record("ReadItem", 100, delay_before_call_ms=95, sdk_call_ms=5)
    stats.record("ReadItem", 100, delay_before_call_ms=5, sdk_call_ms=95)
    group = stats.drain_all()[0][0]["fixed_rate_timings"]["success"]
    tails = {name: modules["latency_report"].HdrHistogram.decode(series["hist_b64"]).get_value_at_percentile(99)
             / 1000 for name, series in group.items()}
    assert tails["total"] == pytest.approx(100, rel=0.001)
    assert tails["delay_before_call"] + tails["sdk_call"] > 180


@pytest.mark.parametrize("configured", [None, 10])
def test_fixed_rate_timing_and_schedule_survive_reporter_persistence(modules, monkeypatch, configured):
    workload = importlib.import_module("workload")
    monkeypatch.setenv("WORKLOAD_OPERATIONS", "read")
    monkeypatch.setenv("WORKLOAD_ARRIVAL_RATE", "250")
    monkeypatch.delenv("WORKLOAD_MAX_INFLIGHT", raising=False)
    if configured is not None:
        monkeypatch.setenv("WORKLOAD_MAX_INFLIGHT", str(configured))
    limit = runpy.run_path(str(WORKLOADS / "workload_configs.py"))["WORKLOAD_MAX_INFLIGHT"]
    monkeypatch.setattr(workload, "WORKLOAD_MAX_INFLIGHT", limit)
    monkeypatch.setenv("WORKLOAD_NUM_CLIENTS", "1")
    monkeypatch.setenv("WORKLOAD_USE_SYNC", "false")
    monkeypatch.setattr(workload, "get_perf_config", lambda: {
        "enabled": True, "results_endpoint": "https://unused.invalid",
        "report_interval": 60, "workload_id": f"baseline-read-driver-{STAMP}",
        "commit_sha": "b" * 40, "driver_commit": "a" * 40,
    })
    monkeypatch.setattr(workload.PerfReporter, "start", lambda self: None)
    stats, reporter = workload._start_reporter()
    reporter._container = Rows()
    stats.record("ReadItem", 25, delay_before_call_ms=20, sdk_call_ms=5)
    schedule = {**schedule_record(), "max_inflight": limit}
    stats.record_schedule(schedule)
    reporter.stop()
    row, done = reporter._container.rows
    assert row["duration_kind"] == "total"
    assert row["fixed_rate_timings"]["success"]["sdk_call"]["max_observed_ms"] == 5
    assert row["config_max_inflight"] == limit
    assert done["fixed_rate_schedules"] == [schedule]
    assert modules["perf_validate"].check_completion(Rows([row, done]), "baseline-", STAMP)[0]


@pytest.mark.parametrize("missing", ["schedule", "timings"])
def test_fixed_rate_completion_requires_evidence_without_version(modules, missing):
    row = fixed_rate_row(modules)
    done = completion(row, fixed_rate_schedules=[schedule_record()])
    if missing == "schedule":
        del done["fixed_rate_schedules"]
    else:
        del row["fixed_rate_timings"]
    ok, _ = modules["perf_validate"].check_completion(Rows([row, done]), "baseline-", STAMP)
    assert not ok


def test_ten_slots_hold_eleventh_call_and_stop_drains_only_launched_work(modules, monkeypatch):
    utils = modules["workload_utils"]
    monkeypatch.setattr(utils, "WORKLOAD_MIX", {})
    clock = {"now": 20_000_000, "first": True}

    def now():
        if clock["first"]:
            clock["first"] = False
            return 0
        return clock["now"]

    monkeypatch.setattr(utils.time, "perf_counter_ns", now)
    stats = modules["perf_stats"].Stats()
    launched = []

    async def run():
        stop = asyncio.Event()
        release = asyncio.Event()
        ten_started = asyncio.Event()

        class Container:
            async def read_item(self, *args, **kwargs):
                launched.append(1)
                if len(launched) == 10:
                    ten_started.set()
                await release.wait()
                clock["now"] = 100_000_000
                return {}

        async def stop_at_limit(slots, stop_event):
            await ten_started.wait()
            clock["now"] = 40_000_000
            stop.set()
            release.set()
            return False

        monkeypatch.setattr(utils, "_wait_for_launch_slot", stop_at_limit)
        await utils.run_fixed_rate(Container(), [], stats, ["read"], 1000, 10, stop)

    asyncio.run(run())
    schedule = stats.schedule_snapshot()[0]
    assert len(launched) == schedule["launched_count"] == schedule["peak_inflight"] == 10
    assert schedule["scheduled_count"] == 40
    assert schedule["not_launched_count"] == 30
    assert schedule["limit_wait_count"] == 1
    assert schedule["limit_wait_ms"] == 20
    assert schedule["scheduling_seconds"] == 0.04  # excludes the 100-ms drain endpoint
    assert stats.drain_all()[0][0]["count"] == 10


@pytest.mark.parametrize("planned_stop,not_launched", [(True, 0), (False, 1)])
def test_late_stop_observation_does_not_count_an_undue_slot(modules, monkeypatch, planned_stop, not_launched):
    utils = modules["workload_utils"]
    clock = {"now": 0}
    monkeypatch.setattr(utils.time, "perf_counter_ns", lambda: clock["now"])
    stats = modules["perf_stats"].Stats()

    async def run():
        stop = asyncio.Event()
        built = []

        async def wait_until_slot():
            await asyncio.sleep(0)  # Let the scheduled task start before advancing the clock.
            # The second timer expires late, after the planned stop at 1.9 ms.
            clock["now"] = 1_000_000 if len(built) == 1 else 2_400_000
            raise asyncio.TimeoutError

        monkeypatch.setattr(stop, "wait", wait_until_slot)

        async def call(**kwargs):
            return {}

        def build_call(op):
            built.append(op)
            if len(built) == 3:
                stop.set()
            return "ReadItem", call, (), {}

        await utils.run_fixed_rate(
            None, [], stats, ["read"], 1000, 10, stop, build_call=build_call,
            window_ns=(0, 1_900_000) if planned_stop else None,
        )

    asyncio.run(run())
    schedule = stats.schedule_snapshot()[0]
    assert schedule["launched_count"] == 2
    assert schedule["not_launched_count"] == not_launched


@pytest.mark.parametrize("stall", ["before_start", "in_call", "before_task"])
def test_fixed_rate_stall_does_not_extend_planned_window(modules, monkeypatch, stall):
    utils = modules["workload_utils"]
    stats = modules["perf_stats"].Stats()
    now = 55_000_000 if stall == "before_start" else 0
    monkeypatch.setattr(utils.time, "perf_counter_ns", lambda: now)
    calls = []

    async def call():
        nonlocal now
        calls.append(now)
        now = 55_000_000
        return {}

    async def run():
        def stall_loop():
            nonlocal now
            now = 55_000_000
        if stall == "before_task":
            asyncio.get_running_loop().call_soon(stall_loop)
        await utils.run_fixed_rate(
            None, [], stats, ["read"], 100, 10, asyncio.Event(),
            build_call=lambda op: ("ReadItem", call, (), {}), window_ns=(0, 20_000_000),
        )

    asyncio.run(run())
    schedule, = stats.schedule_snapshot()
    assert calls == ([0] if stall == "in_call" else [])
    assert schedule["scheduling_seconds"] == 0.02
    assert schedule["scheduled_count"] == 2
    assert schedule["launched_count"] == len(calls)
    assert schedule["peak_inflight"] == len(calls)
    assert schedule["not_launched_count"] == 2 - len(calls)


def test_fixed_rate_rechecks_clock_after_early_wakeup(modules, monkeypatch):
    utils = modules["workload_utils"]
    stats = modules["perf_stats"].Stats()
    now = 0
    starts = []
    sleep = asyncio.sleep

    async def wake_early(delay):
        nonlocal now
        await sleep(0)
        now += min(round(delay * 1_000_000_000), 5_000_000)

    async def call():
        starts.append(now)
        return {}

    def build_call(op):
        return "ReadItem", call, (), {}

    monkeypatch.setattr(utils.time, "perf_counter_ns", lambda: now)
    monkeypatch.setattr(asyncio, "sleep", wake_early)
    asyncio.run(utils.run_fixed_rate(
        None, [], stats, ["read"], 100, 10, build_call=build_call, window_ns=(0, 20_000_000),
    ))
    assert starts == [0, 10_000_000]


def test_fixed_rate_fractional_interval_excludes_end_boundary(modules, monkeypatch):
    utils = modules["workload_utils"]
    stats = modules["perf_stats"].Stats()
    monkeypatch.setattr(utils.time, "perf_counter_ns", lambda: 1_000_000_000)
    asyncio.run(utils.run_fixed_rate(None, [], stats, ["read"], 70, 10, window_ns=(0, 1_000_000_000)))
    schedule, = stats.schedule_snapshot()
    assert schedule["scheduled_count"] == schedule["not_launched_count"] == 70


@pytest.mark.parametrize("gate,issue,expected_exit", [
    ("--fixed-rate-gate", "none", 0), ("--fixed-rate-gate", "unlaunched", 1), ("--fixed-rate-gate", "slow", 1),
    ("--point-read-gate", "none", 1),
])
def test_fixed_rate_gate_checks_every_operation(modules, monkeypatch, capsys, gate, issue, expected_exit):
    row = fixed_rate_row(modules, delay_ms=1, sdk_ms=1, workload_id=f"baseline-create-driver-{STAMP}",
                         operation="CreateItem")
    if issue == "slow":
        row["interval_duration_seconds"] = 0.005  # 200/s achieved against 250/s planned
    schedule = schedule_record(**({"scheduled_count": 2, "not_launched_count": 1} if issue == "unlaunched" else {}))
    report = modules["latency_report"]
    monkeypatch.setattr(report, "_connect", lambda: Rows([row, completion(row, fixed_rate_schedules=[schedule])]))
    monkeypatch.setattr(sys, "argv", ["latency_report", "--run-id", STAMP, gate])
    with pytest.raises(SystemExit) as result:
        report.main()
    assert result.value.code == expected_exit
    output = capsys.readouterr().out
    if gate == "--fixed-rate-gate":
        assert "### FIXED-RATE GATE ###" in output and "create driver: achieved rate within 5%" in output
        assert "p99 <=" not in output
    else:
        assert "[FAIL] read driver row exists" in output


@pytest.mark.parametrize("cancel", [False, True])
def test_waiting_for_capacity_stops_without_leaking_slot_or_task(modules, cancel):
    utils = modules["workload_utils"]

    async def run():
        slots = asyncio.Semaphore(1)
        await slots.acquire()
        stop = asyncio.Event()
        waiter = asyncio.create_task(utils._wait_for_launch_slot(slots, stop))
        await asyncio.sleep(0)
        if cancel:
            waiter.cancel()
            with pytest.raises(asyncio.CancelledError):
                await waiter
        else:
            stop.set()
            assert await waiter is False
        slots.release()
        await asyncio.wait_for(slots.acquire(), timeout=1)
        assert slots.locked()
        assert len(asyncio.all_tasks()) == 1

    asyncio.run(run())


def test_slot_is_returned_when_stop_and_capacity_arrive_together(modules):
    async def run():
        slots = asyncio.Semaphore(1)
        stop = asyncio.Event()
        stop.set()
        assert await modules["workload_utils"]._wait_for_launch_slot(slots, stop) is False
        assert not slots.locked()
    asyncio.run(run())


def test_overflow_is_reported_instead_of_a_clipped_p99(modules, capsys):
    row = fixed_rate_row(modules, delay_ms=70_000, sdk_ms=5)
    report = modules["latency_report"]
    cells, _ = report._aggregate(Rows([row]), "baseline-", STAMP)
    cell = cells[("read", "driver")]
    assert math.isnan(report._pctile_ms(cell, 99))
    report._print_fixed_rate_details(cell)
    output = capsys.readouterr().out
    assert "max_observed=70005.000" in output and "overflow=1" in output
    assert "p99=nan" in output


def test_unknown_old_overflow_evidence_cannot_hide_known_clipping(modules):
    old = fixed_rate_row(modules)
    del old["latency_overflow_count"]
    clipped = fixed_rate_row(modules, delay_ms=70_000, sdk_ms=1)
    report = modules["latency_report"]
    for rows in ([old, clipped], [clipped, old]):
        cell = report._aggregate(Rows(rows), "baseline-", STAMP)[0][("read", "driver")]
        assert cell["latency_overflow_unknown"] and cell["latency_overflow_count"] == 1
        assert math.isnan(report._pctile_ms(cell, 99))


def test_component_histograms_pool_across_reporting_windows(modules):
    first = fixed_rate_row(modules, delay_ms=1, sdk_ms=2)
    second = fixed_rate_row(modules, delay_ms=20, sdk_ms=5,
                            interval_number=2, interval_id="process-1-2", elapsed_seconds=120)
    done = completion(first, interval_count=2, summary_count=2, total_count=2, fixed_rate_schedules=[
        schedule_record(scheduled_count=2, launched_count=2)])
    cell = modules["latency_report"]._aggregate(Rows([first, second, done]), "baseline-", STAMP)[0][("read", "driver")]
    for name in ("delay_before_call", "sdk_call", "total"):
        assert cell["timings"]["success"][name]["hist"].total_count == 2
    assert cell["schedule"]["launched_count"] == 2


def test_primary_sdk_latency_pools_components_without_mutating_total(modules):
    rows = [fixed_rate_row(modules, delay_ms=20, sdk_ms=2),
            fixed_rate_row(modules, delay_ms=40, sdk_ms=8)]
    report = modules["latency_report"]
    original = report._aggregate(Rows(rows), "baseline-", STAMP)[0][("read", "driver")]
    selected = report._latency_view(original, "sdk-call")
    assert selected["hist"].total_count == 2
    assert report._mean_ms(selected) == pytest.approx(5, rel=0.001)
    assert report._pctile_ms(selected, 99) == pytest.approx(8, rel=0.001)
    assert report._pctile_ms(original, 99) == pytest.approx(48, rel=0.001)
    assert original["duration_kinds"] == {"total"}
    assert selected["duration_kinds"] == {"sdk_call"}
    assert report._latency_view(original, "total") is original


@pytest.mark.parametrize("rate", [250, 0])
def test_whole_query_rows_report_with_configured_timing_kind(modules, rate):
    row = fixed_rate_row(modules, delay_ms=20, sdk_ms=5, operation="QueryItems", duration_kind="whole_query",
                         config_arrival_rate=rate, workload_id=f"baseline-query-driver-{STAMP}")
    cell = modules["latency_report"]._aggregate(Rows([row]), "baseline-", STAMP)[0][("query", "driver")]
    assert cell["duration_kinds"] == ({"total"} if rate else {"sdk_call"})
    bad = {**row, "duration_kind": "sdk_call" if rate else "total"}
    with pytest.raises(ValueError, match="Duration kind disagrees"):
        modules["latency_report"]._aggregate(Rows([bad]), "baseline-", STAMP)


@pytest.mark.parametrize("missing", ["all", "one"])
def test_primary_sdk_latency_never_falls_back_to_total(modules, missing):
    first = fixed_rate_row(modules)
    del first["fixed_rate_timings"]
    rows = [first] if missing == "all" else [first, fixed_rate_row(modules)]
    report = modules["latency_report"]
    cell = report._aggregate(Rows(rows), "baseline-", STAMP)[0][("read", "driver")]
    selected = report._latency_view(cell, "sdk-call")
    assert math.isnan(report._pctile_ms(selected, 99))
    assert math.isnan(report._mean_ms(selected))
    assert "pooled latency unavailable" in report._fmt_cell("read", "driver", selected)
    assert not math.isnan(report._pctile_ms(cell, 99))


@pytest.mark.parametrize("component", ["delay", "sdk"])
def test_primary_sdk_latency_uses_its_own_overflow_evidence(modules, component):
    row = fixed_rate_row(modules, delay_ms=70_000 if component == "delay" else 1,
                         sdk_ms=70_000 if component == "sdk" else 5)
    report = modules["latency_report"]
    cell = report._aggregate(Rows([row]), "baseline-", STAMP)[0][("read", "driver")]
    assert math.isnan(report._pctile_ms(cell, 99))
    selected = report._latency_view(cell, "sdk-call")
    if component == "sdk":
        assert math.isnan(report._pctile_ms(selected, 99))
    else:
        assert report._pctile_ms(selected, 99) == pytest.approx(5, rel=0.001)


def test_send_and_wait_primary_sdk_latency_preserves_existing_histogram(modules):
    row = measurement(modules, config_arrival_rate=0)
    report = modules["latency_report"]
    cell = report._aggregate(Rows([row]), "baseline-", STAMP)[0][("read", "driver")]
    assert report._latency_view(cell, "sdk-call") is cell
    with pytest.raises(ValueError, match="fixed-rate"):
        report._latency_view(cell, "total")


@pytest.mark.parametrize("metric,expected_exit", [(None, 0), ("sdk-call", 0), ("total", 1)])
def test_report_summary_and_gate_use_same_latency_metric(
        modules, monkeypatch, capsys, metric, expected_exit):
    row = fixed_rate_row(modules, delay_ms=20, sdk_ms=3)
    rows = [row, completion(row, fixed_rate_schedules=[schedule_record()])]
    report = modules["latency_report"]
    monkeypatch.setattr(report, "_connect", lambda: Rows(rows))
    argv = ["latency_report", "--run-id", STAMP, "--point-read-gate"]
    if metric is not None:
        argv.extend(["--latency-metric", metric])
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(SystemExit) as result:
        report.main()
    assert result.value.code == expected_exit
    output = capsys.readouterr().out
    selected = metric or "sdk-call"
    label = "total" if metric == "total" else "SDK-call"
    assert f"Primary latency metric: {selected}" in output
    assert output.count(f"duration={selected}") == 1
    assert f"driver: {label} p99 <= 4 ms" in output
    driver_line = next(line for line in output.splitlines() if "read     driver" in line)
    assert ("p99= 23.01" if metric == "total" else "p99=  3.00") in driver_line
    assert "success total duration: samples=1 p99=23.007" in output
    assert "success delay before SDK call: samples=1" in output
    assert "limit_waits=0" in output


@pytest.mark.parametrize("sdk_ms", [4.002, 5, 70_000])
def test_sdk_call_gate_rejects_above_target_and_overflow(modules, monkeypatch, capsys, sdk_ms):
    row = fixed_rate_row(modules, delay_ms=0, sdk_ms=sdk_ms)
    report = modules["latency_report"]
    monkeypatch.setattr(report, "_connect", lambda: Rows([
        row, completion(row, fixed_rate_schedules=[schedule_record()])]))
    monkeypatch.setattr(sys, "argv", [
        "latency_report", "--run-id", STAMP, "--point-read-gate"])
    with pytest.raises(SystemExit) as result:
        report.main()
    assert result.value.code == 1
    assert "[FAIL] driver: SDK-call p99 <= 4 ms" in capsys.readouterr().out


@pytest.mark.parametrize("p99,expected_exit", [(3.999, 0), (4.0, 0), (4.001, 1)])
def test_sdk_call_gate_uses_inclusive_unrounded_target(modules, monkeypatch, capsys, p99, expected_exit):
    row = fixed_rate_row(modules, delay_ms=0, sdk_ms=3)
    report = modules["latency_report"]
    monkeypatch.setattr(report, "_connect", lambda: Rows([
        row, completion(row, fixed_rate_schedules=[schedule_record()])]))
    original_pctile = report._pctile_ms
    monkeypatch.setattr(report, "_pctile_ms",
                        lambda cell, percentile: p99 if percentile == 99 else original_pctile(cell, percentile))
    monkeypatch.setattr(sys, "argv", [
        "latency_report", "--run-id", STAMP, "--point-read-gate"])
    with pytest.raises(SystemExit) as result:
        report.main()
    assert result.value.code == expected_exit
    verdict = "PASS" if expected_exit == 0 else "FAIL"
    assert f"[{verdict}] driver: SDK-call p99 <= 4 ms ({p99:.3f} ms)" in capsys.readouterr().out


def test_missing_one_clients_schedule_is_rejected(modules):
    row = fixed_rate_row(modules, config_num_clients=2)
    done = completion(row, fixed_rate_schedules=[schedule_record()])
    with pytest.raises(ValueError, match="client schedules"):
        modules["perf_validate"].check_completion(Rows([row, done]), "baseline-", STAMP)


def test_multiple_clients_schedules_reconcile_with_process_totals(modules):
    first = fixed_rate_row(modules, config_num_clients=2)
    second = {**first, "interval_id": "process-1-2", "interval_number": 2, "elapsed_seconds": 120}
    done = completion(first, interval_count=2, summary_count=2, total_count=2, fixed_rate_schedules=[
        schedule_record(), schedule_record(schedule_id="schedule-2")])
    assert modules["perf_validate"].check_completion(Rows([first, second, done]), "baseline-", STAMP)[0]
    cell = modules["latency_report"]._aggregate(Rows([first, second, done]), "baseline-", STAMP)[0][("read", "driver")]
    assert cell["schedule"]["scheduled_count"] == 2


def test_waiting_for_capacity_resumes_and_releases_exactly_one_slot(modules):
    async def run():
        slots = asyncio.Semaphore(1)
        await slots.acquire()
        waiter = asyncio.create_task(modules["workload_utils"]._wait_for_launch_slot(slots, asyncio.Event()))
        await asyncio.sleep(0)
        slots.release()
        assert await waiter is True
        assert slots.locked()
        slots.release()
        await slots.acquire()
        assert slots.locked()
        assert len(asyncio.all_tasks()) == 1
    asyncio.run(run())


@pytest.mark.parametrize("missing", ["timings", "schedule", "overflow"])
def test_older_rows_never_invent_new_measurements(modules, missing, capsys):
    row = fixed_rate_row(modules)
    done = completion(row, fixed_rate_schedules=[schedule_record()])
    if missing == "timings":
        del row["fixed_rate_timings"]
    elif missing == "schedule":
        del done["fixed_rate_schedules"]
    else:
        del row["latency_overflow_count"]
    report = modules["latency_report"]
    cell = report._aggregate(Rows([row, done]), "baseline-", STAMP)[0][("read", "driver")]
    print(report._fmt_cell("read", "driver", cell))
    report._print_fixed_rate_details(cell)
    output = capsys.readouterr().out
    assert "unavailable" in output or "incomplete" in output


@pytest.mark.parametrize("issue", ["none", "wait", "unlaunched", "missing", "overflow"])
def test_point_read_gate_requires_unconstrained_complete_timing(modules, monkeypatch, issue):
    row = fixed_rate_row(modules, delay_ms=1, sdk_ms=1)
    schedule = schedule_record()
    if issue == "wait":
        schedule.update(limit_wait_count=1, limit_wait_ms=0.5)
    elif issue == "unlaunched":
        schedule.update(scheduled_count=2, not_launched_count=1)
    elif issue == "overflow":
        row = fixed_rate_row(modules, delay_ms=70_000, sdk_ms=1)
    done = completion(row, fixed_rate_schedules=[schedule])
    if issue == "missing":
        del done["fixed_rate_schedules"]
    report = modules["latency_report"]
    monkeypatch.setattr(report, "_connect", lambda: Rows([row, done]))
    monkeypatch.setattr(sys, "argv", [
        "latency_report", "--run-id", STAMP, "--point-read-gate"])
    with pytest.raises(SystemExit) as result:
        report.main()
    assert result.value.code == (0 if issue == "none" else 1)


def test_mixed_fixed_rate_schedule_is_counted_once(modules):
    read = fixed_rate_row(modules, workload_id=f"mixed-blend-driver-{STAMP}")
    patch = {**read, "operation": "PatchItem"}
    done = completion(read, summary_count=2, total_count=2, fixed_rate_schedules=[
        schedule_record(scheduled_count=2, launched_count=2)])
    per_op, blended, _ = modules["mixed_report"]._aggregate(Rows([read, patch, done]), "mixed-", STAMP)
    assert blended["driver"]["schedule"]["launched_count"] == 2
    assert blended["driver"]["window_s"] == read["interval_duration_seconds"]
    assert blended["driver"]["timings"]["success"]["sdk_call"]["hist"].total_count == 2
    assert per_op[("driver", "read")]["timings"]["success"]["sdk_call"]["hist"].total_count == 1


def test_timing_population_mismatch_is_rejected(modules):
    row = fixed_rate_row(modules)
    row["fixed_rate_timings"]["success"]["sdk_call"]["count"] = 2
    with pytest.raises(ValueError, match="population"):
        modules["latency_report"]._aggregate(Rows([row]), "baseline-", STAMP)


def test_schedule_population_mismatch_is_rejected(modules):
    row = fixed_rate_row(modules)
    done = completion(row, fixed_rate_schedules=[schedule_record(scheduled_count=2, launched_count=2)])
    with pytest.raises(ValueError, match="Launched"):
        modules["perf_validate"].check_completion(Rows([row, done]), "baseline-", STAMP)


def test_total_and_sdk_call_durations_cannot_be_pooled(modules):
    fixed = fixed_rate_row(modules)
    waiting = measurement(modules, config_arrival_rate=0)
    with pytest.raises(ValueError, match="Cannot combine"):
        modules["latency_report"]._aggregate(Rows([fixed, waiting]), "baseline-", STAMP)


@pytest.mark.parametrize("use_async", [False, True])
def test_create_cleanup_failure_is_separate_from_successful_create(modules, use_async):
    utils = modules["workload_utils"]
    stats = modules["perf_stats"].Stats()

    class Container:
        def create_item(self, body, **kwargs):
            return body

        def delete_item(self, *args, **kwargs):
            raise RuntimeError("cleanup failed")

    class AsyncContainer(Container):
        async def create_item(self, body, **kwargs):
            return super().create_item(body, **kwargs)

        async def delete_item(self, *args, **kwargs):
            return super().delete_item(*args, **kwargs)

    if use_async:
        asyncio.run(utils.create_item_concurrently(AsyncContainer(), [], 1, stats))
    else:
        utils.create_item(Container(), [], 1, stats)

    reporter = modules["perf_reporter"].PerfReporter(
        stats, {"report_interval": 60, "workload_id": "create-cleanup",
                "commit_sha": "x", "driver_commit": "y"})
    reporter._container = Rows()
    reporter.stop()
    summaries = {
        row["operation"]: row for row in reporter._container.rows
        if row["record_type"] == "measurement"
    }
    assert set(summaries) == {"CreateItem", "CreateItemCleanUpFailure"}
    assert summaries["CreateItem"]["count"] == 1
    assert summaries["CreateItem"]["errors"] == 0
    assert summaries["CreateItemCleanUpFailure"]["count"] == 0
    assert summaries["CreateItemCleanUpFailure"]["errors"] == 1
    errors = [row for row in reporter._container.rows if row["record_type"] == "error"]
    assert len(errors) == 1
    assert errors[0]["operation"] == "CreateItemCleanUpFailure"
    assert errors[0]["error_message"] == "cleanup failed"
    final = reporter._container.rows[-1]
    assert final["record_type"] == "completion"
    assert final["total_count"] == 1 and final["total_errors"] == 1


@pytest.mark.parametrize("use_async", [False, True])
def test_delete_setup_failure_is_not_a_successful_delete(modules, use_async):
    utils = modules["workload_utils"]
    stats = modules["perf_stats"].Stats()

    class Container:
        def create_item(self, *args, **kwargs):
            raise RuntimeError("setup failed")

        def delete_item(self, *args, **kwargs):
            pytest.fail("Delete issued after setup failed")

    class AsyncContainer(Container):
        async def create_item(self, *args, **kwargs):
            return super().create_item(*args, **kwargs)

        async def delete_item(self, *args, **kwargs):
            return super().delete_item(*args, **kwargs)

    if use_async:
        asyncio.run(utils.delete_item_concurrently(AsyncContainer(), [], 1, stats))
    else:
        utils.delete_item(Container(), [], 1, stats)

    reporter = modules["perf_reporter"].PerfReporter(
        stats, {"report_interval": 60, "workload_id": "delete-setup",
                "commit_sha": "x", "driver_commit": "y"})
    reporter._container = Rows()
    reporter.stop()
    summary, error, final = reporter._container.rows
    assert summary["record_type"] == "measurement"
    assert summary["operation"] == "DeleteItemSetUpFailure"
    assert summary["count"] == 0 and summary["errors"] == 1
    assert error["record_type"] == "error"
    assert error["operation"] == "DeleteItemSetUpFailure"
    assert error["error_message"] == "setup failed"
    assert final["record_type"] == "completion"
    assert final["total_count"] == 0 and final["total_errors"] == 1


def test_straddling_warmup_window_is_excluded(modules):
    assert not modules["perf_results"].post_warmup(
        {"elapsed_seconds": 610, "interval_duration_seconds": 60}, 600)
    assert modules["perf_results"].post_warmup(
        {"elapsed_seconds": 660, "interval_duration_seconds": 60}, 600)
