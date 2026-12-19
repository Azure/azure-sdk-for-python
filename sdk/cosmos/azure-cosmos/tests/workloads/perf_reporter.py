# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Background reporter that drains Stats and upserts PerfResult documents to Cosmos DB."""

import logging
import multiprocessing
import os
import socket
import threading
import time
import uuid
import gc
from datetime import datetime, timezone
from multiprocessing.managers import BaseManager

import psutil
from azure.cosmos import CosmosClient
from azure.identity import DefaultAzureCredential

from perf_reporting_config import _safe_int_env
from perf_stats import Stats
from workload_config_helpers import configured_driver_ppcb, manage_client_lifecycle
import perf_backend_counters as backend_counters

try:
    from azure.cosmos import __version__ as _AZURE_COSMOS_VERSION
except Exception:
    _AZURE_COSMOS_VERSION = "unknown"

logger = logging.getLogger(__name__)


def _get_sdk_version() -> str:
    """Return the azure-cosmos SDK version string."""
    return _AZURE_COSMOS_VERSION


def _get_cpu_percent(process) -> float:
    """Get current process CPU percent."""
    return process.cpu_percent(interval=None)


def _get_cpu_times(process) -> tuple:
    """Read cumulative process user/system CPU times.

    Differences are measurements at the underlying counter's resolution, not
    exact attribution to a particular operation or backend.
    """
    t = process.cpu_times()
    return float(t.user), float(t.system)


def _get_gc_stats() -> tuple:
    """Read cumulative Python GC counters.

    Correlation with latency is a diagnostic clue, not proof of causation or
    that the SDK is uninvolved.
    """
    stats = gc.get_stats()
    return tuple(sum(g[name] for g in stats) for name in ("collections", "collected", "uncollectable"))


def _get_memory_bytes(process) -> int:
    """Get current process RSS in bytes."""
    return process.memory_info().rss


def _get_thread_count(process) -> int:
    """Read the process's OS thread count.

    This includes all process threads, not only driver-owned threads.
    """
    return process.num_threads()


def _get_system_cpu_percent() -> float:
    """Get system-wide CPU percent."""
    return psutil.cpu_percent(interval=None)


def _get_system_memory() -> tuple:
    """Get system total and used memory in bytes."""
    mem = psutil.virtual_memory()
    return mem.total, mem.used


def _counter_delta(current, previous):
    return current - previous if current is not None and previous is not None and current >= previous else -1


class _ResultsWriter:
    def __init__(self, endpoint, database, container):
        credential = os.environ.get("RESULTS_COSMOS_KEY") or DefaultAzureCredential()
        self._client = CosmosClient(endpoint, credential)
        try:
            self._container = self._client.get_database_client(database).get_container_client(container)
        except Exception:
            self._client.close()
            raise

    def upsert_item(self, document):
        self._container.upsert_item(document)

    def close(self):
        self._client.close()


class _ResultsManager(BaseManager):
    pass


_ResultsManager.register("writer", _ResultsWriter, exposed=("upsert_item", "close"))


class PerfReporter:
    """Drain shared stats and write result documents from a daemon thread.

    Reporting failures are logged where caught, but drained data is not
    guaranteed durable. Locks, sampling, encoding, and writes can affect the
    workload; isolation and zero measurement overhead are not guaranteed.
    """

    def __init__(self, stats: Stats, config: dict):
        self._stats = stats
        self._config = config
        self._stop_event = threading.Event()
        self._thread = None
        self._flush_lock = threading.Lock()
        self._client = None
        self._manager = None
        self._container = None
        self._failure = None
        self._after_load = config.get("report_after_load", False)
        self._measurement_started = False
        self._measurement_end = None
        self._warmup_ms = []
        self._process_id = str(uuid.uuid4())
        self._interval_number = 0
        self._summary_count = 0
        self._total_count = 0
        self._total_errors = 0
        self._hostname = socket.gethostname()
        self._sdk_version = _get_sdk_version()
        self._process = psutil.Process()
        # Monotonic time of the last successful drain. Each row stores the actual
        # seconds it covers (interval_duration_seconds = now - this), so throughput is
        # count / interval_duration_seconds. If a flush is skipped the next drain covers a
        # longer window, which keeps req/s correct instead of too high.
        self._last_flush_monotonic = time.monotonic()
        # Reporter start (monotonic), for the elapsed_seconds each row carries so
        # warmup windows can be dropped later. Reset in _run after the CPU warmup
        # so elapsed starts at the first real window.
        self._start_monotonic = self._last_flush_monotonic
        # Baselines for the per-window CPU and GC deltas, primed in _run after
        # warmup and advanced on every flush. Initialised here so a flush that runs
        # before _run still has something to subtract.
        self._last_cpu_user, self._last_cpu_system = _get_cpu_times(self._process)
        self._last_gc_collections, self._last_gc_collected, self._last_gc_uncollectable = (
            _get_gc_stats()
        )
        # Backend-counter baselines, advanced like the CPU/GC baselines so each row
        # carries the per-window count of operations the binding layer handled
        # (execute_calls) and that the binding counted (binding_calls).
        # None for binding means the binding layer has no counter; we store -1 then.
        self._last_execute_calls = backend_counters.execute_count()
        self._last_page_fetches = backend_counters.page_fetch_count()
        self._last_binding_calls = backend_counters.binding_operation_count()
        self._last_attempt_calls = backend_counters.binding_attempt_count()
        self._last_retry_calls = backend_counters.binding_retry_count()
        # Which backend and binding build produced these records; a customer build has no binding counters.
        self._backend = backend_counters.BACKEND
        self._binding_build_kind = backend_counters.binding_build_kind()
        self._queue_requested = backend_counters.requested_queue_mode()

    def start(self):
        """Start the background reporting thread (daemon)."""
        if self._after_load:
            return
        self._thread = threading.Thread(
            target=self._run, daemon=True, name="perf-reporter"
        )
        self._thread.start()
        logger.info(
            "PerfReporter started (interval=%ds, workload_id=%s)",
            self._config["report_interval"],
            self._config["workload_id"],
        )

    def stop(self):
        """Stop the reporter and flush final results."""
        if self._after_load and self._measurement_end is None:
            operation = self._config.get("measurement_operation", "read")
            raise RuntimeError(f"Incomplete {operation} measurement; no results will be published")
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=30)
        # Final flush — only if background thread has stopped to avoid concurrent writes
        if self._thread and self._thread.is_alive():
            raise RuntimeError("PerfReporter thread still alive; final results are incomplete")
        else:
            try:
                with self._flush_lock:
                    self._ensure_container()
                    self._flush()
                    self._write_completion()
            except Exception as e:
                self._failure = e
                logger.warning("PerfReporter final flush failed: %s", e)
        if self._client:
            try:
                self._client.close()
            except Exception as exc:
                self._failure = exc
                logger.warning("PerfReporter client cleanup failed: %s", exc)
        if self._manager:
            self._manager.shutdown()
        if self._failure is not None:
            raise RuntimeError("PerfReporter failed; this run is incomplete") from self._failure
        logger.info("PerfReporter stopped")

    def begin_measurement(self, warmup_ms):
        if not self._after_load or self._measurement_started:
            raise RuntimeError("Deferred measurement can only begin once")
        self._warmup_ms = list(warmup_ms)
        self._reset_baselines()
        self._measurement_started = True

    def finish_measurement(self):
        if not self._measurement_started or self._measurement_end is not None:
            raise RuntimeError("Deferred measurement is not running")
        # Freeze the boundary before client cleanup, histogram encoding or results setup.
        self._measurement_end = {
            "monotonic": time.monotonic(),
            "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
            "cpu_times": _get_cpu_times(self._process),
            "gc": _get_gc_stats(),
            "execute": backend_counters.execute_count(),
            "page_fetches": backend_counters.page_fetch_count(),
            "binding": backend_counters.binding_operation_count(),
            "attempt": backend_counters.binding_attempt_count(),
            "retry": backend_counters.binding_retry_count(),
            "queue": backend_counters.completion_mode(self._queue_requested),
            "cpu": _get_cpu_percent(self._process),
            "memory": _get_memory_bytes(self._process),
            "threads": _get_thread_count(self._process),
            "system_cpu": _get_system_cpu_percent(),
            "system_memory": _get_system_memory(),
        }

    def _metric(self, name, read):
        return self._measurement_end[name] if self._measurement_end is not None else read()

    def _measurement_metadata(self):
        queue = {
            "queue_requested": self._queue_requested,
            "queue_actual": self._metric("queue", lambda: backend_counters.completion_mode(self._queue_requested)),
        }
        if not self._after_load:
            return queue
        operation = self._config.get("measurement_operation", "read")
        metadata = {
            **queue,
            "reporting_mode": "after_load",
            "latency_population": "post_warmup",
            "measurement_target_seconds": self._config["measurement_seconds"],
            "measurement_concurrency": self._config.get("measurement_concurrency", 1),
            "measurement_scheduling": (
                "fixed_rate" if self._config.get("measurement_arrival_rate", 0) > 0
                else "continuous_refill" if self._config.get("measurement_concurrency", 1) > 1 else "serial"
            ),
            "measurement_includes_inflight_drain": True,
            "warmup_operation": operation,
            "warmup_count": len(self._warmup_ms),
            "warmup_ms": self._warmup_ms,
        }
        if operation == "read":
            metadata.update(warmup_read_count=len(self._warmup_ms), warmup_read_ms=self._warmup_ms)
        elif operation == "query":
            metadata["query_measurement"] = self._config["query_measurement"]
        else:
            metadata["measurement_item_namespace"] = os.environ["WORKLOAD_ITEM_NAMESPACE"]
            if operation == "delete":
                metadata["measurement_delete_pool"] = self._config.get("measurement_delete_pool", 0)
                metadata["measurement_maintenance_concurrency"] = self._config.get("measurement_maintenance_concurrency", 1)
        return metadata

    def _run(self):
        try:
            self._run_reporting()
        except Exception as exc:
            self._failure = exc
            logger.warning("PerfReporter thread failed: %s", exc)

    def _run_reporting(self):
        """Reporter loop: every interval, write the collected numbers out.

        The results client is built on the first loop pass, so a results
        account that is briefly unreachable at startup does not stop the
        reporter for the whole run -- it just retries next interval.
        """
        self._reset_baselines()
        while not self._stop_event.wait(timeout=self._config["report_interval"]):
            try:
                with self._flush_lock:
                    self._ensure_container()
                    self._flush()
            except Exception as e:
                self._failure = e
                logger.warning("PerfReporter flush failed: %s", e)

    def _reset_baselines(self):
        # Prime counters; this does not warm SDK reads.
        _get_cpu_percent(self._process)
        _get_system_cpu_percent()

        # Start the window clock now, after warmup, so the first row's
        # interval_duration_seconds reflects the first interval rather than any startup gap
        # between construction and the thread actually running.
        self._last_flush_monotonic = time.monotonic()
        self._start_monotonic = self._last_flush_monotonic
        # Re-prime the CPU/GC baselines at the same instant the window clock
        # starts, so the first interval's deltas line up with its duration.
        self._last_cpu_user, self._last_cpu_system = _get_cpu_times(self._process)
        self._last_gc_collections, self._last_gc_collected, self._last_gc_uncollectable = (
            _get_gc_stats()
        )
        # Reset the backend-counter baselines at the same instant, so the first
        # post-warmup interval's execute/binding deltas line up with its duration.
        self._last_execute_calls = backend_counters.execute_count()
        self._last_page_fetches = backend_counters.page_fetch_count()
        self._last_binding_calls = backend_counters.binding_operation_count()
        self._last_attempt_calls = backend_counters.binding_attempt_count()
        self._last_retry_calls = backend_counters.binding_retry_count()

    def _write_completion(self):
        if self._failure is not None:
            raise RuntimeError("Earlier reporting failure prevents completion") from self._failure
        self._container.upsert_item({
            "id": f"{self._process_id}-completion",
            "partition_key": self._process_id,
            "record_type": "completion",
            "workload_id": self._config["workload_id"],
            "process_id": self._process_id,
            "interval_count": self._interval_number,
            "summary_count": self._summary_count,
            "total_count": self._total_count,
            "total_errors": self._total_errors,
            "config_backend": self._backend,
            "binding_build_kind": self._binding_build_kind,
            "fixed_rate_schedules": self._stats.schedule_snapshot(),
            **self._measurement_metadata(),
        })

    def _ensure_container(self):
        """Create the results client and container on the first call."""
        if self._container is not None:
            return

        endpoint = self._config["results_endpoint"]
        if not endpoint:
            raise ValueError("RESULTS_COSMOS_URI is not set")

        # Native counters are process-wide. Periodic reporting must not add
        # its own client setup or result writes to subsequent workload windows.
        # Deferred runs have already frozen all measurements before connecting.
        writer = _ResultsWriter
        if not self._after_load:
            if self._manager is None:
                manager = _ResultsManager(ctx=multiprocessing.get_context("spawn"))
                manager.start()
                self._manager = manager
            writer = self._manager.writer
        self._client = self._container = writer(
            endpoint, self._config["results_database"], self._config["results_container"]
        )

    def _flush(self):
        """Drain stats and upsert PerfResult + ErrorResult documents."""
        if self._container is None:
            return

        now = self._metric("timestamp", lambda: datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"))
        cpu = self._metric("cpu", lambda: _get_cpu_percent(self._process))
        mem = self._metric("memory", lambda: _get_memory_bytes(self._process))
        threads = self._metric("threads", lambda: _get_thread_count(self._process))
        sys_cpu = self._metric("system_cpu", _get_system_cpu_percent)
        sys_total, sys_used = self._metric("system_memory", _get_system_memory)

        concurrency = _safe_int_env("COSMOS_CONCURRENT_REQUESTS", 100)
        target_database = os.environ.get("COSMOS_DATABASE", "")
        target_container = os.environ.get("COSMOS_CONTAINER", "")
        preferred = os.environ.get("COSMOS_PREFERRED_LOCATIONS", "")
        excluded = os.environ.get("COSMOS_CLIENT_EXCLUDED_LOCATIONS", "")
        # Record the per-op timeout and arrival mode on every row, so two rows can
        # be checked for the same policy later. arrival_rate == 0.0 means
        # send-and-wait; > 0 means fixed-rate at that ops/sec per client.
        request_timeout = float(os.environ.get("COSMOS_REQUEST_TIMEOUT", "0"))
        try:
            arrival_rate = float(os.environ.get("WORKLOAD_ARRIVAL_RATE", "0") or "0")
        except (ValueError, TypeError):
            arrival_rate = 0.0
        max_inflight = self._config.get("max_inflight")
        if max_inflight is None:
            from workload_configs import WORKLOAD_MAX_INFLIGHT
            max_inflight = WORKLOAD_MAX_INFLIGHT
        # How many client processes shared this workload, and whether the run
        # used the sync client. Both are recorded because arrival_rate alone
        # does not describe the arrival process: the sync client ignores
        # WORKLOAD_ARRIVAL_RATE and runs a send-and-wait, so a row with
        # use_sync == True was unpaced no matter what arrival_rate says.
        num_clients = _safe_int_env("WORKLOAD_NUM_CLIENTS", 1)
        use_sync = os.environ.get("WORKLOAD_USE_SYNC", "false").lower() == "true"
        multi_write = (
            os.environ.get("COSMOS_USE_MULTIPLE_WRITABLE_LOCATIONS", "false").lower()
            == "true"
        )
        proxy_enabled = (
            os.environ.get("WORKLOAD_USE_PROXY", "false").lower() == "true"
        )
        # Preserve the saved field's negative meaning for existing report readers.
        skip_close = not manage_client_lifecycle()
        workload_mix = os.environ.get("WORKLOAD_MIX", "").strip()
        doc_profile = os.environ.get("WORKLOAD_DOC_PROFILE", "default").strip().lower()

        summaries, errors = self._stats.drain_all()
        if not summaries and not errors:
            return
        self._interval_number += 1
        interval_id = f"{self._process_id}-{self._interval_number}"
        self._summary_count += len(summaries)
        self._total_count += sum(s["count"] for s in summaries)
        self._total_errors += sum(s["errors"] for s in summaries)
        # The drain is when these counts stop accumulating, so measure the window
        # here. It is normally the configured interval, but longer when a previous
        # flush was skipped; storing it keeps count / interval_duration_seconds accurate.
        now_monotonic = self._metric("monotonic", time.monotonic)
        interval_duration_seconds = now_monotonic - self._last_flush_monotonic
        self._last_flush_monotonic = now_monotonic
        # Seconds since the (post-warmup) reporter start, so a query can drop
        # warmup windows instead of letting cold start decide the result.
        elapsed_seconds = now_monotonic - self._start_monotonic
        # Process CPU-time delta, including reporter and other concurrent work.
        # Per-operation attribution requires a suitable isolated workload.
        cur_cpu_user, cur_cpu_system = self._metric("cpu_times", lambda: _get_cpu_times(self._process))
        cpu_user_seconds = round(max(0.0, cur_cpu_user - self._last_cpu_user), 4)
        cpu_system_seconds = round(max(0.0, cur_cpu_system - self._last_cpu_system), 4)
        cpu_seconds = round(cpu_user_seconds + cpu_system_seconds, 4)
        self._last_cpu_user, self._last_cpu_system = cur_cpu_user, cur_cpu_system
        # Process-wide GC activity. Correlation with a latency tail does not
        # establish causation or predict how the backends compare.
        cur_gc_collections, cur_gc_collected, cur_gc_uncollectable = self._metric("gc", _get_gc_stats)
        gc_collections = max(0, cur_gc_collections - self._last_gc_collections)
        gc_collected = max(0, cur_gc_collected - self._last_gc_collected)
        gc_uncollectable = max(0, cur_gc_uncollectable - self._last_gc_uncollectable)
        self._last_gc_collections = cur_gc_collections
        self._last_gc_collected = cur_gc_collected
        self._last_gc_uncollectable = cur_gc_uncollectable
        # Worst event-loop scheduling delay this window (ms); 0 on the sync path or
        # when the monitor is off. A large value does not identify the cause.
        loop_lag_max_ms = round(self._stats.drain_loop_lag(), 3)
        # Process-wide counter deltas: normal Python execute returns and
        # instrumented binding entries (-1 when unavailable). Window boundaries
        # and unrelated calls limit attribution to the measured operations.
        cur_execute_calls = self._metric("execute", backend_counters.execute_count)
        execute_calls = max(0, cur_execute_calls - self._last_execute_calls)
        self._last_execute_calls = cur_execute_calls
        cur_page_fetches = self._metric("page_fetches", backend_counters.page_fetch_count)
        page_fetches = max(0, cur_page_fetches - self._last_page_fetches)
        self._last_page_fetches = cur_page_fetches
        cur_binding_raw = self._metric("binding", backend_counters.binding_operation_count)
        binding_calls = _counter_delta(cur_binding_raw, self._last_binding_calls)
        self._last_binding_calls = cur_binding_raw
        # Diagnostics-counter deltas (-1 when unavailable). Only recorded
        # contexts contribute; retry counting also depends on retained records.
        # They do not establish fixed per-operation round-trip counts.
        cur_attempt_raw = self._metric("attempt", backend_counters.binding_attempt_count)
        attempt_calls = _counter_delta(cur_attempt_raw, self._last_attempt_calls)
        self._last_attempt_calls = cur_attempt_raw
        cur_retry_raw = self._metric("retry", backend_counters.binding_retry_count)
        retry_calls = _counter_delta(cur_retry_raw, self._last_retry_calls)
        self._last_retry_calls = cur_retry_raw
        runtime_backend = backend_counters.runtime_backend()
        # Earliest-N per-op durations since process start (not reset per window), so
        # a cold-start analyzer can pool the first calls across processes. Same for
        # every summary row of this flush; keyed per op below.
        for s in summaries:
            cold_samples = self._warmup_ms if self._after_load else s["cold_first_n_ms"]
            doc = {
                "id": str(uuid.uuid4()),
                "partition_key": str(uuid.uuid4()),
                "workload_id": self._config["workload_id"],
                "record_type": "measurement",
                "process_id": self._process_id,
                "interval_id": interval_id,
                "interval_number": self._interval_number,
                "commit_sha": self._config["commit_sha"],
                "driver_commit": self._config["driver_commit"],
                "hostname": self._hostname,
                "TIMESTAMP": now,  # ALL_CAPS to match the azure-sdk-for-rust PerfResults schema
                "operation": s["operation"],
                "count": s["count"],
                "errors": s["errors"],
                "throttled_429": s["throttled_429"],
                # Actual seconds this row covers, so throughput is
                # count / interval_duration_seconds. Do not divide count by the configured
                # interval; that is wrong for merged windows and the final flush.
                "interval_duration_seconds": interval_duration_seconds,
                # Seconds since (post-warmup) start, so warmup windows can be
                # dropped from the result.
                "elapsed_seconds": elapsed_seconds,
                "min_ms": round(s["min_ms"], 3),
                "max_ms": round(s["max_ms"], 3),
                "mean_ms": round(s["mean_ms"], 3),
                "p50_ms": round(s["p50_ms"], 3),
                "p90_ms": round(s["p90_ms"], 3),
                "p99_ms": round(s["p99_ms"], 3),
                "p99_9_ms": round(s.get("p99_9_ms", 0.0), 3),
                # Base64 HdrHistogram for this window (None on an all-errors row).
                # Lets an offline analyzer merge every window of a point for a true
                # pooled p50/p99/p99.9, which the per-window scalars cannot give.
                "hist_b64": s.get("hist_b64"),
                "duration_kind": "total" if arrival_rate > 0 and not use_sync else "sdk_call",
                "fixed_rate_timings": s["fixed_rate_timings"],
                "latency_overflow_count": s["latency_overflow_count"],
                # Cold-start sample: the very first call's latency (ms) for this op
                # since process start, and the earliest calls as a warm-up curve.
                # Not reset per window, so short one-flush processes each contribute
                # one first-call sample the analyzer can pool. Present on every row of
                # a process but identical across its rows; the curve is capped so this
                # does not bloat every result document (the analyzer only needs the
                # first several points to see where latency settles).
                "cold_first_ms": (
                    round(cold_samples[0], 3) if cold_samples else None
                ),
                "cold_first_n_ms": [
                    round(v, 3) for v in cold_samples
                ],
                # Mean of captured request-charge samples. Matching means alone
                # do not establish identical backend work or complete accounting.
                "mean_ru": round(s.get("mean_ru", 0.0), 3),
                # Raw RU total and sample count, so a cross-window average can be
                # count-weighted (SUM(ru_sum)/SUM(ru_count)) rather than an average
                # of per-window means.
                "ru_sum": round(s.get("ru_sum", 0.0), 4),
                "ru_count": s.get("ru_count", 0),
                # Header-derived duration samples, pooled separately from client
                # durations. Independent tails cannot isolate per-call overhead.
                # A sample-count mismatch requires checking header/callback coverage.
                "server_count": s.get("server_count", 0),
                "server_p50_ms": round(s.get("server_p50_ms", 0.0), 3),
                "server_p99_ms": round(s.get("server_p99_ms", 0.0), 3),
                "server_p99_9_ms": round(s.get("server_p99_9_ms", 0.0), 3),
                "server_hist_b64": s.get("server_hist_b64"),
                "cpu_percent": round(cpu, 1),
                # CPU-seconds in this window, from the cpu_times() delta. Compare as
                # CPU-seconds per 1k ops on single-op runs. cpu_user/system split it.
                "cpu_seconds": cpu_seconds,
                "cpu_user_seconds": cpu_user_seconds,
                "cpu_system_seconds": cpu_system_seconds,
                # Process-wide GC counts; correlation with latency is not causation.
                "gc_collections": gc_collections,
                "gc_collected": gc_collected,
                "gc_uncollectable": gc_uncollectable,
                # Worst event-loop scheduling delay this window (ms); 0 on the sync
                # path or when the monitor is off; this does not identify a cause.
                "loop_lag_max_ms": loop_lag_max_ms,
                "memory_bytes": mem,
                # All process OS threads, not a driver-owned-thread census.
                # Compare with RSS as a clue, not proof of a leak or its absence.
                "thread_count": threads,
                "system_cpu_percent": round(sys_cpu, 1),
                "system_total_memory_bytes": sys_total,
                "system_used_memory_bytes": sys_used,
                "sdk_language": "python",
                "sdk_version": self._sdk_version,
                "config_backend": self._backend,
                "runtime_backend": runtime_backend,
                "execute_calls": execute_calls,
                "page_fetches": page_fetches,
                "binding_calls": binding_calls,
                "binding_build_kind": self._binding_build_kind,
                # Recorded native diagnostics counts, with the coverage limits
                # described above. -1 means unavailable, not zero attempts/retries.
                "attempt_calls": attempt_calls,
                "retry_calls": retry_calls,
                "config_concurrency": concurrency,
                "config_database": target_database,
                "config_container": target_container,
                "config_application_region": preferred,
                "config_excluded_regions": excluded,
                "config_request_timeout": request_timeout,
                "config_arrival_rate": arrival_rate,
                "config_num_clients": num_clients,
                "config_use_sync": use_sync,
                "config_max_inflight": max_inflight,
                "config_workload_mix": workload_mix,
                "config_doc_profile": doc_profile,
                "config_ppcb_enabled": configured_driver_ppcb(),
                "config_multi_write_enabled": multi_write,
                "config_proxy_enabled": proxy_enabled,
                "config_skip_close": skip_close,
                **self._measurement_metadata(),
            }
            if self._after_load:
                doc["measured_first_n_ms"] = s["cold_first_n_ms"]
            if "query_counts" in s:
                settings = self._config.get("query_measurement", {}).get("execution_settings", {})
                # With RU recording off ("response_hook" off) RU is unavailable: none recorded, never a partial count.
                expected_ru = 0 if settings.get("response_hook") == "off" else s["count"]
                if s["query_counts"]["completed"] != s["count"] or s["ru_count"] != expected_ru:
                    raise RuntimeError("Whole-query result and RU populations do not match successful queries")
                doc["query_counts"] = s["query_counts"]
                doc["duration_kind"] = "whole_query"
                doc["query_tail_support"] = {
                    "minimum_nominal_tail_samples": 10,
                    "p99_under_sampled": s["count"] < 1000,
                    "p99_9_under_sampled": s["count"] < 10000,
                }
            try:
                self._container.upsert_item(doc)
            except Exception as e:
                self._failure = e
                logger.warning(
                    "PerfReporter upsert failed for %s: %s", s["operation"], e
                )

        for err in errors:
            doc = {
                "id": str(uuid.uuid4()),
                "partition_key": str(uuid.uuid4()),
                "workload_id": self._config["workload_id"],
                "record_type": "error",
                "process_id": self._process_id,
                "commit_sha": self._config["commit_sha"],
                "driver_commit": self._config["driver_commit"],
                "hostname": self._hostname,
                "TIMESTAMP": now,  # ALL_CAPS to match the azure-sdk-for-rust PerfResults schema
                "operation": err["operation"],
                "error_message": err["error_message"][:2000],
                "source_message": err["source_message"][:4000],
                "sdk_language": "python",
                "config_backend": self._backend,
                "binding_build_kind": self._binding_build_kind,
                "config_database": target_database,
                "config_container": target_container,
                "config_workload_mix": workload_mix,
                "config_doc_profile": doc_profile,
                "error_status_code": err.get("error_status_code"),
                "error_sub_status_code": err.get("error_sub_status_code"),
            }
            try:
                self._container.upsert_item(doc)
            except Exception as e:
                self._failure = e
                logger.warning("PerfReporter error upsert failed: %s", e)
