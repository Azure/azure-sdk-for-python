#!/usr/bin/env python3
# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Unified Cosmos DB workload — operations and sync/async controlled by env vars.

Environment variables:
  WORKLOAD_OPERATIONS  comma-separated operations (default: read,create,upsert,replace,delete,patch)
  WORKLOAD_USE_SYNC    use the sync client instead of async (default: false)
  WORKLOAD_READ_MEASUREMENT_SECONDS  opt-in serial async read duration after 3
                                    warm-up reads; report only after load (default: 0)
  WORKLOAD_MEASUREMENT_SECONDS  equivalent mode for any single operation;
                               writes require a saved ownership manifest (default: 0)
  WORKLOAD_MEASUREMENT_MANIFEST  ownership file created by profiling_restore_orders.py --initialize
  WORKLOAD_ITEM_NAMESPACE  namespace from that manifest; must be empty before a bounded write run
  WORKLOAD_DELETE_ITEM_COUNT  items prepared before bounded deletes, including warm-up (required for delete);
                              fixed-rate deletes need 3 + ceil(rate * seconds) + 1
  COSMOS_CONCURRENT_REQUESTS  bounded operations (point and query) continuously refill this many slots
                              (explicit value required)
  WORKLOAD_ARRIVAL_RATE  with WORKLOAD_MEASUREMENT_SECONDS, pace any bounded operation (point or query) at
                         this many calls/sec (requires COSMOS_CONCURRENT_REQUESTS=1)
  WORKLOAD_MAINTENANCE_CONCURRENCY  owned-item preparation/cleanup concurrency for a bounded write,
                                   outside measurement (default: 1)
  WORKLOAD_QUERY_MANIFEST  versioned query suite with policies, parameters and expected results
  WORKLOAD_QUERY_SCENARIO  cross_partition, aggregate, full_text, vector, hybrid, single_tenant,
                           cross_filter, distinct or offset_limit (bounded async only)
  WORKLOAD_DELETE_POOL_SEAL  bounded delete: hold prepared IDs in one tuple, no membership set (default: false)
  WORKLOAD_OP_TIMING_FILE  bounded point slots: write start/end perf_counter_ns of each measured call
  WORKLOAD_POOL_GC_CHECK  with WORKLOAD_OP_TIMING_FILE, full collection before measurement and record
                          whether the pool is GC-tracked (verification runs only; default: false)
  WORKLOAD_OP_DETAIL      with WORKLOAD_OP_TIMING_FILE, also write <file>.detail: per call server time,
                          SDK-reported duration, request count and activity ID (default: false)
"""

import asyncio
import gc
import os
import signal
import threading
import time

from azure.cosmos.aio import CosmosClient as AsyncClient
from azure.cosmos import CosmosClient as SyncClient
from harness_sdk_compat import PURE_PYTHON_RUNTIME, PURE_PYTHON_SDK, diagnostics_logging_kwargs, resolve_backend_name

import perf_backend_counters as backend_counters
from workload_configs import (
    CLIENT_EXCLUDED_LOCATIONS,
    CONCURRENT_QUERIES,
    CONCURRENT_REQUESTS,
    COSMOS_CONTAINER,
    COSMOS_CREDENTIAL,
    COSMOS_DATABASE,
    COSMOS_URI,
    ENABLE_DIAGNOSTICS_LOGGING,
    PREFERRED_LOCATIONS,
    REQUEST_EXCLUDED_LOCATIONS,
    WORKLOAD_ARRIVAL_RATE,
    WORKLOAD_GC_FREEZE,
    WORKLOAD_LOOP_LAG_MONITOR,
    WORKLOAD_MAX_INFLIGHT,
    WORKLOAD_MIX,
    WORKLOAD_NUM_CLIENTS,
    WORKLOAD_OPERATIONS,
    WORKLOAD_MANAGE_CLIENT_LIFECYCLE,
    WORKLOAD_READ_MEASUREMENT_SECONDS,
    WORKLOAD_MEASUREMENT_SECONDS,
    WORKLOAD_DELETE_ITEM_COUNT,
    WORKLOAD_MAINTENANCE_CONCURRENCY,
    WORKLOAD_QUERY_MANIFEST,
    WORKLOAD_QUERY_SCENARIO,
    WORKLOAD_USE_SYNC,
)
from workload_utils import (
    _loop_lag_monitor,
    create_item,
    create_item_concurrently,
    create_logger,
    delete_item,
    delete_item_concurrently,
    get_user_agent_suffix,
    mixed_wave_concurrently,
    patch_item,
    patch_item_concurrently,
    query_items,
    query_items_concurrently,
    read_item,
    read_item_concurrently,
    replace_item,
    replace_item_concurrently,
    run_fixed_rate,
    upsert_item,
    upsert_item_concurrently,
)

# Perf reporting is optional: it needs hdrhistogram and psutil. If they are not
# installed the import fails and the workload still runs, just without reporting.
try:
    from perf_reporting_config import get_perf_config
    from perf_stats import Stats
    from perf_reporter import PerfReporter
    _PERF_IMPORT_ERROR = None
except ImportError as exc:
    get_perf_config = Stats = PerfReporter = None
    _PERF_IMPORT_ERROR = exc


_gc_frozen = False


def _measurement_seconds():
    return WORKLOAD_MEASUREMENT_SECONDS or WORKLOAD_READ_MEASUREMENT_SECONDS


def _measurement_operation():
    return "read" if WORKLOAD_READ_MEASUREMENT_SECONDS else next(iter(WORKLOAD_OPERATIONS))


def _measurement_concurrency():
    # The legacy read-only duration is always serial.
    return 1 if WORKLOAD_READ_MEASUREMENT_SECONDS else CONCURRENT_REQUESTS


def _start_reporter(query_scenario=None):
    """Return a started (Stats, PerfReporter) pair, or (None, None).

    Returns (None, None) when the optional perf dependencies are missing or when
    reporting is disabled or has no results endpoint configured.
    """
    if _measurement_seconds() and os.environ.get("PERF_ENABLED", "true").lower() != "true":
        raise ValueError("Bounded measurements require PERF_ENABLED=true")
    if get_perf_config is None:
        if os.environ.get("PERF_ENABLED", "true").lower() == "true":
            raise RuntimeError("Performance reporting dependencies are missing") from _PERF_IMPORT_ERROR
        return None, None
    perf_reporting_config = get_perf_config()
    if _measurement_seconds():
        perf_reporting_config.update(
            report_after_load=True, measurement_seconds=_measurement_seconds(),
            measurement_operation=_measurement_operation(),
            measurement_concurrency=_measurement_concurrency(),
            measurement_arrival_rate=WORKLOAD_ARRIVAL_RATE if WORKLOAD_MEASUREMENT_SECONDS else 0,
            measurement_delete_pool=WORKLOAD_DELETE_ITEM_COUNT,
            measurement_maintenance_concurrency=WORKLOAD_MAINTENANCE_CONCURRENCY,
        )
        if _measurement_operation() == "query":
            from workload_queries import build_identity, load_scenario
            query_scenario = query_scenario or load_scenario(WORKLOAD_QUERY_MANIFEST, WORKLOAD_QUERY_SCENARIO)
            query_scenario.validate_results_target(perf_reporting_config)
            perf_reporting_config["query_measurement"] = {
                **query_scenario.metadata(),
                "build": build_identity(query_scenario.manifest["expected_driver_commit"]),
            }
    if perf_reporting_config["enabled"] and perf_reporting_config["results_endpoint"]:
        stats = Stats()
        reporter = PerfReporter(stats, perf_reporting_config)
        reporter.start()
        return stats, reporter
    if perf_reporting_config["enabled"]:
        raise ValueError("PERF_ENABLED=true requires RESULTS_COSMOS_URI")
    if _measurement_seconds():
        raise ValueError("Bounded measurements require PERF_ENABLED=true")
    return None, None


def _wrap_backend_for_counting(client, is_async, client_logger):
    """Verify the Rust item-operation client and record its class.

    Item operations, feed pages and resource requests reach the Rust binding through the
    item-operation client's raw send method. Wrap it to count each normal return: a feed
    page as a page fetch, anything else as an execute. Exceptions are not counted, and a
    normal return is not itself proof of successful service work.
    """

    item_client = getattr(getattr(client, "client_connection", None), "item_client", None)
    if PURE_PYTHON_SDK and item_client is None:
        # The pure-Python SDK has no item-operation client; resolve_backend_name already refused any label but core-python.
        backend_counters.set_runtime_backend(PURE_PYTHON_RUNTIME)
        client_logger.info("backend check: label=%s runtime_backend=%s", resolve_backend_name(None), PURE_PYTHON_RUNTIME)
        return
    runtime_name = backend_counters.install_binding_wrapper(client, is_async)
    backend_counters.set_runtime_backend(runtime_name)
    client_logger.info("backend check: label=rust runtime_backend=%s", runtime_name)


def _maybe_freeze_gc(client_logger):
    """Freeze the GC once per process, after warmup, when WORKLOAD_GC_FREEZE is set.

    gc.freeze() stops existing objects from being rescanned, which keeps GC pauses
    out of the latency tail. Off by default so a normal run measures the SDK with
    GC included. The module flag makes this run only once when clients share a process.
    """
    global _gc_frozen
    if WORKLOAD_GC_FREEZE and not _gc_frozen:
        _gc_frozen = True
        gc.freeze()
        client_logger.info("GC frozen after warmup (WORKLOAD_GC_FREEZE=true)")


def _install_async_stop(stop_event):
    """Handle SIGINT/SIGTERM by setting stop_event for a graceful stop.

    The load loops never finish on their own; the run is bounded externally by
    ``timeout --signal=INT``. Without a handler that signal raises KeyboardInterrupt
    at a random await, which can abandon the client's async close half-done and
    leave the Rust runtime threads alive so the process never exits. The handler
    just sets the event; the loops poll it between waves and exit normally, so the
    finally blocks close the client cleanly.

    add_signal_handler works only on the POSIX main thread. Elsewhere it is
    unavailable, so we return False and the caller keeps the KeyboardInterrupt fallback.
    """
    loop = asyncio.get_running_loop()
    installed = False
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
            installed = True
        except (NotImplementedError, RuntimeError, ValueError):
            # Not the main thread of a POSIX process (e.g. Windows Proactor loop).
            pass
    return installed


async def _run_bounded_operations(point, stats, reporter, stop_event, client_logger):
    name = point.operation.capitalize()
    warmup = Stats()
    for _ in range(3):
        if stop_event.is_set():
            raise RuntimeError(f"{name} measurement interrupted during warm-up")
        await point.run(warmup)
    summaries, errors = warmup.drain_all()
    if (errors or len(summaries) != 1 or summaries[0]["errors"]
            or summaries[0]["count"] != 3):
        raise RuntimeError(f"{name} warm-up failed; refusing to start measurement")
    if stop_event.is_set():
        raise RuntimeError(f"{name} measurement interrupted during warm-up")
    _maybe_freeze_gc(client_logger)
    if hasattr(point, "begin_op_timing"):
        point.begin_op_timing()
    reporter.begin_measurement(warmup.first_ms_snapshot()[point.label])
    duration_elapsed = False
    load_stop = asyncio.Event()
    stop_requested_ns = None

    def end_load():
        nonlocal duration_elapsed, stop_requested_ns
        # The planned end, not when the timer callback ran; a late callback must not
        # count one more scheduled call that was never due.
        stop_requested_ns = planned_stop_ns
        duration_elapsed = True
        load_stop.set()

    loop = asyncio.get_running_loop()
    deadline = loop.time() + _measurement_seconds()
    planned_stop_ns = time.perf_counter_ns() + int(_measurement_seconds() * 1_000_000_000)
    timer = loop.call_later(_measurement_seconds(), end_load)
    relay = asyncio.create_task(stop_event.wait())
    relay.add_done_callback(lambda _: load_stop.set())
    monitor = asyncio.create_task(_loop_lag_monitor(stats)) if WORKLOAD_LOOP_LAG_MONITOR else None
    concurrency = _measurement_concurrency()
    failed = False

    async def worker():
        nonlocal failed
        try:
            while not stop_event.is_set() and not duration_elapsed and not failed and loop.time() < deadline:
                succeeded = await point.run(stats)
                if concurrency > 1 and point.operation == "delete" and succeeded is False:
                    raise RuntimeError("Concurrent delete failed; measurement is incomplete")
        except BaseException:
            # Stop refilling other slots, but let their issued calls finish before cleanup.
            failed = True
            raise

    try:
        if WORKLOAD_MEASUREMENT_SECONDS and WORKLOAD_ARRIVAL_RATE > 0:
            if hasattr(point, "bind_stats"):
                point.bind_stats(stats)
            await run_fixed_rate(
                point.container, REQUEST_EXCLUDED_LOCATIONS, stats, {point.operation},
                WORKLOAD_ARRIVAL_RATE, WORKLOAD_MAX_INFLIGHT, load_stop, build_call=point.build_call,
                stop_requested_ns=lambda: stop_requested_ns,
            )
        elif concurrency == 1:
            await worker()
        else:
            workers = [asyncio.create_task(worker()) for _ in range(concurrency)]
            try:
                await asyncio.gather(*workers)
            finally:
                await asyncio.gather(*workers, return_exceptions=True)
        if stop_event.is_set():
            raise RuntimeError(f"{name} measurement interrupted; discard this run and restart")
        if hasattr(point, "end_op_timing"):
            point.end_op_timing(planned_stop_ns)
        reporter.finish_measurement()
    finally:
        timer.cancel()
        relay.cancel()
        try:
            await relay
        except asyncio.CancelledError:
            pass
        if monitor is not None:
            monitor.cancel()
            try:
                await monitor
            except asyncio.CancelledError:
                pass


async def run_workload_async(client_id, client_logger, stats=None, reporter=None,
                             stop_event=None):
    """Async workload loop — default mode."""
    ops = WORKLOAD_OPERATIONS
    query_scenario = None
    if _measurement_seconds() and _measurement_operation() == "query":
        from workload_queries import load_scenario
        query_scenario = load_scenario(WORKLOAD_QUERY_MANIFEST, WORKLOAD_QUERY_SCENARIO)

    owns_reporter = False
    if stats is None and stop_event is None:
        stats, reporter = _start_reporter(query_scenario) if query_scenario else _start_reporter()
        owns_reporter = stats is not None

    # A None stop_event means the single-client path, so install the handler here.
    # Multi-client mode passes in one shared event with the handler already set, so
    # one signal stops every client (a per-client handler would overwrite the others).
    if stop_event is None:
        stop_event = asyncio.Event()
        _install_async_stop(stop_event)

    measurement_finished = False
    try:
        client = AsyncClient(
            COSMOS_URI, COSMOS_CREDENTIAL,
            preferred_locations=PREFERRED_LOCATIONS,
            excluded_locations=CLIENT_EXCLUDED_LOCATIONS,
            logger=client_logger,
            user_agent_suffix=get_user_agent_suffix(client_id),
            **diagnostics_logging_kwargs(ENABLE_DIAGNOSTICS_LOGGING),
        )
        if WORKLOAD_MANAGE_CLIENT_LIFECYCLE:
            await client.__aenter__()

        try:
            db = client.get_database_client(COSMOS_DATABASE)
            cont = db.get_container_client(COSMOS_CONTAINER)
            await asyncio.sleep(1)
            _wrap_backend_for_counting(client, is_async=True, client_logger=client_logger)
            if not _measurement_seconds():
                _maybe_freeze_gc(client_logger)

            # One loop-lag monitor per process. Only the single-client path starts
            # it here; multi-client mode starts one in run_multi_client_async.
            monitor_task = None
            if (owns_reporter and WORKLOAD_LOOP_LAG_MONITOR and stats is not None
                    and not _measurement_seconds()):
                monitor_task = asyncio.create_task(_loop_lag_monitor(stats))

            try:
                if _measurement_seconds():
                    if query_scenario is not None:
                        from workload_queries import QueryMeasurement
                        point = QueryMeasurement(cont, query_scenario)
                    else:
                        from workload_isolation import PointMeasurement
                        point = PointMeasurement(cont, _measurement_operation())
                    try:
                        await point.prepare(stop_event)
                        await _run_bounded_operations(point, stats, reporter, stop_event, client_logger)
                    finally:
                        await point.cleanup()
                elif WORKLOAD_ARRIVAL_RATE > 0:
                    # Fixed-rate load at WORKLOAD_ARRIVAL_RATE ops/sec per client. It
                    # does not wait between waves and times each op from its intended
                    # start, so the tail includes time spent waiting to be issued.
                    await run_fixed_rate(
                        cont, REQUEST_EXCLUDED_LOCATIONS, stats, ops,
                        WORKLOAD_ARRIVAL_RATE, WORKLOAD_MAX_INFLIGHT, stop_event,
                    )
                else:
                    # Send-and-wait load: each op launches CONCURRENT_REQUESTS calls and
                    # waits for the whole wave before the next op runs. A wave does not
                    # refill as calls finish, so in-flight decays from N toward 0, and
                    # the enabled ops run one phase at a time. Read achieved req/s from
                    # the rows as count / interval_duration_seconds, not from concurrency / latency.
                    #
                    # The loop runs until stop_event is set between waves, so the run
                    # ends by falling out of the loop. KeyboardInterrupt is only the
                    # fallback when the signal handler could not be installed; we catch
                    # it and break so the finally blocks close the client cleanly.
                    try:
                        while not stop_event.is_set():
                            try:
                                if WORKLOAD_MIX:
                                    # Blended wave: one process issues a weighted mix
                                    # of ops all in flight together (realistic app
                                    # traffic), instead of one op type per phase.
                                    await mixed_wave_concurrently(
                                        cont, REQUEST_EXCLUDED_LOCATIONS,
                                        CONCURRENT_REQUESTS, WORKLOAD_MIX, stats,
                                    )
                                else:
                                    if "create" in ops:
                                        await create_item_concurrently(
                                            cont, REQUEST_EXCLUDED_LOCATIONS, CONCURRENT_REQUESTS, stats
                                        )
                                    if "upsert" in ops:
                                        await upsert_item_concurrently(
                                            cont, REQUEST_EXCLUDED_LOCATIONS, CONCURRENT_REQUESTS, stats
                                        )
                                    if "replace" in ops:
                                        await replace_item_concurrently(
                                            cont, REQUEST_EXCLUDED_LOCATIONS, CONCURRENT_REQUESTS, stats
                                        )
                                    if "read" in ops:
                                        await read_item_concurrently(
                                            cont, REQUEST_EXCLUDED_LOCATIONS, CONCURRENT_REQUESTS, stats
                                        )
                                    if "patch" in ops:
                                        await patch_item_concurrently(
                                            cont, REQUEST_EXCLUDED_LOCATIONS, CONCURRENT_REQUESTS, stats
                                        )
                                    if "delete" in ops:
                                        await delete_item_concurrently(
                                            cont, REQUEST_EXCLUDED_LOCATIONS, CONCURRENT_REQUESTS, stats
                                        )
                                    if "query" in ops:
                                        await query_items_concurrently(
                                            cont, REQUEST_EXCLUDED_LOCATIONS, CONCURRENT_QUERIES, stats
                                        )
                            except Exception:
                                client_logger.exception("Workload scheduling failed")
                                raise
                    except KeyboardInterrupt:
                        client_logger.info("Stop signal received; shutting down cleanly.")
            finally:
                if monitor_task is not None:
                    monitor_task.cancel()
                    try:
                        await monitor_task
                    except Exception:
                        pass
        finally:
            if WORKLOAD_MANAGE_CLIENT_LIFECYCLE:
                await client.__aexit__(None, None, None)
        measurement_finished = True
    finally:
        if reporter and owns_reporter and (not _measurement_seconds() or measurement_finished):
            reporter.stop()


def run_workload_sync(client_id, client_logger):
    """Sync workload loop — used when WORKLOAD_USE_SYNC=true."""
    ops = WORKLOAD_OPERATIONS

    # Blended traffic is an async, concurrent concept; sync mode is fully serial
    # (real concurrency 1), so a "blend" here would just be per-op phases mislabeled.
    # Fail fast rather than silently ignore the mix and publish misleading numbers.
    if WORKLOAD_MIX:
        raise RuntimeError(
            "WORKLOAD_MIX (blended traffic) is not supported in sync mode "
            "(WORKLOAD_USE_SYNC=true); sync mode is fully serial. Run blended "
            "workloads in async mode (WORKLOAD_USE_SYNC=false)."
        )

    # The sync loop has no event loop, so a signal handler sets a threading flag the
    # loop polls between waves. It does not raise, so a signal cannot interrupt the
    # client close; the loop falls through and the context manager closes cleanly.
    stop_flag = threading.Event()

    def _on_signal(signum, frame):
        stop_flag.set()

    try:
        signal.signal(signal.SIGINT, _on_signal)
        signal.signal(signal.SIGTERM, _on_signal)
    except (ValueError, OSError):
        # Not the main thread: fall back to default KeyboardInterrupt handling.
        pass

    stats, reporter = _start_reporter()

    try:
        with SyncClient(
            COSMOS_URI,
            COSMOS_CREDENTIAL,
            preferred_locations=PREFERRED_LOCATIONS,
            excluded_locations=CLIENT_EXCLUDED_LOCATIONS,
            logger=client_logger,
            user_agent_suffix=get_user_agent_suffix(client_id),
            **diagnostics_logging_kwargs(ENABLE_DIAGNOSTICS_LOGGING),
        ) as client:
            db = client.get_database_client(COSMOS_DATABASE)
            cont = db.get_container_client(COSMOS_CONTAINER)
            time.sleep(1)
            _wrap_backend_for_counting(client, is_async=False, client_logger=client_logger)
            _maybe_freeze_gc(client_logger)

            # Sync mode is fully serial: each op runs its CONCURRENT_REQUESTS calls
            # one at a time, so real concurrency is 1 and throughput is about
            # 1 / mean latency. Use async mode to drive real concurrency.
            while not stop_flag.is_set():
                try:
                    if "create" in ops:
                        create_item(
                            cont, REQUEST_EXCLUDED_LOCATIONS, CONCURRENT_REQUESTS, stats
                        )
                    if "upsert" in ops:
                        upsert_item(
                            cont, REQUEST_EXCLUDED_LOCATIONS, CONCURRENT_REQUESTS, stats
                        )
                    if "replace" in ops:
                        replace_item(
                            cont, REQUEST_EXCLUDED_LOCATIONS, CONCURRENT_REQUESTS, stats
                        )
                    if "read" in ops:
                        read_item(
                            cont, REQUEST_EXCLUDED_LOCATIONS, CONCURRENT_REQUESTS, stats
                        )
                    if "patch" in ops:
                        patch_item(
                            cont, REQUEST_EXCLUDED_LOCATIONS, CONCURRENT_REQUESTS, stats
                        )
                    if "delete" in ops:
                        delete_item(
                            cont, REQUEST_EXCLUDED_LOCATIONS, CONCURRENT_REQUESTS, stats
                        )
                    if "query" in ops:
                        query_items(
                            cont, REQUEST_EXCLUDED_LOCATIONS, CONCURRENT_QUERIES, stats
                        )
                except Exception:
                    client_logger.exception("Workload scheduling failed")
                    raise
    finally:
        if reporter:
            reporter.stop()


async def run_multi_client_async(prefix, client_logger):
    """Spawn multiple async clients in a single process with shared metrics."""
    stats, reporter = _start_reporter()

    try:
        # One shared stop_event for every client: install the handler once and pass
        # the event to each client, so one signal stops them all.
        stop_event = asyncio.Event()
        _install_async_stop(stop_event)

        tasks = []
        client_ids = []
        for i in range(WORKLOAD_NUM_CLIENTS):
            client_id = f"{prefix}-c{i}"
            client_ids.append(client_id)
            tasks.append(run_workload_async(
                client_id, client_logger, stats=stats, reporter=reporter,
                stop_event=stop_event,
            ))
        # One loop-lag monitor for all clients sharing this loop (the per-client
        # path skips it because owns_reporter is False here).
        monitor_task = None
        if WORKLOAD_LOOP_LAG_MONITOR and stats is not None:
            monitor_task = asyncio.create_task(_loop_lag_monitor(stats))
        try:
            # return_exceptions=True so one client failing does not stop the others
            # in this process. We then inspect the results: a client that dies early
            # would otherwise hide behind the aggregate numbers. Surface every
            # per-client failure and fail the process so a partially dead run is not
            # read as a clean one. (Cancellation on graceful stop is expected.)
            results = await asyncio.gather(*tasks, return_exceptions=True)
            failures = [
                (cid, r)
                for cid, r in zip(client_ids, results)
                if isinstance(r, BaseException)
                and not isinstance(r, asyncio.CancelledError)
            ]
            for cid, r in failures:
                client_logger.error("client %s failed: %r", cid, r)
            if failures:
                raise RuntimeError(
                    f"{len(failures)}/{WORKLOAD_NUM_CLIENTS} client(s) failed: "
                    + ", ".join(cid for cid, _ in failures)
                )
        finally:
            if monitor_task is not None:
                monitor_task.cancel()
                try:
                    await monitor_task
                except Exception:
                    pass
    finally:
        if reporter:
            reporter.stop()


if __name__ == "__main__":
    file_name = os.path.basename(__file__)
    prefix, logger = create_logger(file_name)
    if WORKLOAD_USE_SYNC:
        run_workload_sync(prefix, logger)
    elif WORKLOAD_NUM_CLIENTS > 1:
        asyncio.run(run_multi_client_async(prefix, logger))
    else:
        asyncio.run(run_workload_async(prefix, logger))
