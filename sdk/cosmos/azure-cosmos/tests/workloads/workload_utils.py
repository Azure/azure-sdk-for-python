# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
import asyncio
import hashlib
import math
from collections import Counter
import logging
import os
import random
import time
import traceback
import uuid
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from azure.cosmos.exceptions import CosmosHttpResponseError

from workload_configs import *
import workload_configs as _workload_configs

_NOISY_ERRORS = {404, 409, 412}
_NOISY_SUB_STATUS_CODES = {0, None}
_REQUIRED_ATTRIBUTES = [
    "resource_type",
    "verb",
    "operation_type",
    "status_code",
    "sub_status_code",
    "duration",
]

# Read the charge from each response rather than estimating RU from operation counts.
_REQUEST_CHARGE_HEADER = "x-ms-request-charge"

# Response header carrying the service-reported processing time in milliseconds.
# The binding copies the driver's server_duration_ms field to this wire name.
_SERVER_DURATION_HEADER = "x-ms-request-duration-ms"

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _extra_kwargs(excluded_locations):
    """Build the optional per-call kwargs shared by every operation.

    Adds ``excluded_locations`` when set, and a ``timeout`` (seconds) when
    COSMOS_REQUEST_TIMEOUT > 0.
    """
    extra = {}
    if excluded_locations:
        extra["excluded_locations"] = excluded_locations
    if REQUEST_TIMEOUT and REQUEST_TIMEOUT > 0:
        extra["timeout"] = REQUEST_TIMEOUT
    return extra


def _record_error(stats, operation, error, **timing):
    """Extract Cosmos status codes and record the error in stats."""
    if not stats:
        logging.getLogger(__name__).error("%s failed: %s", operation, error, exc_info=error)
        return
    status_code = sub_status_code = None
    if isinstance(error, CosmosHttpResponseError):
        status_code = error.status_code
        sub_status_code = getattr(error, "sub_status", None)
    stats.record_error(
        operation, str(error), "".join(traceback.format_exception(type(error), error, error.__traceback__)),
        status_code, sub_status_code, **timing
    )


def _result_headers(result):
    """Return a copy of a returned result's response headers, or None if it has none to give."""
    get_headers = getattr(result, "get_response_headers", None)
    return get_headers() if get_headers is not None else None


def _record_response_charge(op_name, stats, result):
    """Record *op_name*'s RU charge and service-reported time from a returned result.

    v5 Python has no ``response_hook``, so this reads the result's own response headers
    through the public ``get_response_headers()``, after the call's latency is recorded.
    Results without headers (None, or a value with no ``get_response_headers``) record nothing,
    so their RU count stays below the success count instead of recording zero.
    """
    if stats is None or _workload_configs.RESPONSE_HOOK == "off":
        return
    headers = _result_headers(result)
    if not headers:
        return
    charge = headers.get(_REQUEST_CHARGE_HEADER)
    if charge is not None:
        try:
            stats.record_ru(op_name, float(charge))
        except (TypeError, ValueError) as exc:
            logging.getLogger(__name__).warning("Invalid request-charge measurement: %s", exc)
    server_ms = headers.get(_SERVER_DURATION_HEADER)
    if server_ms is not None:
        try:
            stats.record_server_ms(op_name, float(server_ms))
        except (TypeError, ValueError) as exc:
            logging.getLogger(__name__).warning("Invalid request-duration measurement: %s", exc)


def _timed_call(op_name, stats, fn, *args, **kwargs):
    """Run *fn*, timing it and recording the result.

    On success it records the latency and RU charge; on failure it records the
    error and returns None instead of raising, so one bad call does not stop the
    batch the caller is looping over.
    """
    start = time.perf_counter_ns()
    try:
        result = fn(*args, **kwargs)
        if stats:
            stats.record(op_name, (time.perf_counter_ns() - start) / 1_000_000)
        _record_response_charge(op_name, stats, result)
        return result
    except Exception as e:
        _record_error(stats, op_name, e)
        return None


async def _timed_call_async(op_name, stats, fn, *args, _return_outcome=False, **kwargs):
    """Await ``fn(*args, **kwargs)``, timing it and recording the result.

    On success it records the latency and then the RU charge from the result's
    headers; on failure it records the error and returns None instead of raising.
    Ownership tracking can request an explicit success flag, including for no-content responses.
    """
    start = time.perf_counter_ns()
    try:
        result = await fn(*args, **kwargs)
        if stats:
            stats.record(op_name, (time.perf_counter_ns() - start) / 1_000_000)
        _record_response_charge(op_name, stats, result)
        return (True, result) if _return_outcome else result
    except Exception as e:
        _record_error(stats, op_name, e)
        return (False, None) if _return_outcome else None


# ---------------------------------------------------------------------------
# Item generation
# ---------------------------------------------------------------------------

def get_user_agent(client_id):
    prefix = USER_AGENT_PREFIX + "-" if USER_AGENT_PREFIX else ""
    return prefix + str(client_id) + "-" + datetime.now().strftime("%Y%m%d-%H%M%S")


def get_user_agent_suffix(client_id):
    # The driver's application label allows only 25 URL-safe ASCII characters.
    label = get_user_agent(client_id)
    return "perf-" + hashlib.sha256(label.encode("utf-8")).hexdigest()[:20]


def _item_keys(suffix):
    if WORKLOAD_DOC_PROFILE == "orders":
        return {"id": f"order-{suffix}", "customerId": f"customer-{suffix}"}
    return {"id": f"test-{suffix}", "pk": f"pk-{suffix}"}


def get_existing_random_keys():
    return _item_keys(random.randint(0, MAX_ITEM_INDEX))


def create_seed_item(index):
    if WORKLOAD_DOC_PROFILE == "orders":
        return {**_item_keys(index), "countryCode": "US", "quantity": 2, "status": "Pending"}
    item = create_random_item()
    item.update(_item_keys(index))
    return item


def _same_shape(actual, expected):
    if isinstance(expected, dict):
        return (
            isinstance(actual, dict)
            and actual.keys() == expected.keys()
            and all(_same_shape(actual[key], value) for key, value in expected.items())
        )
    if isinstance(expected, list):
        return (
            isinstance(actual, list)
            and len(actual) == len(expected)
            and all(_same_shape(a, b) for a, b in zip(actual, expected))
        )
    return type(actual) is type(expected)


def matches_seed_profile(item, index):
    """Return whether a stored item has the ids and document shape of the current profile.

    Generated values differ between items, so this compares fields, value types and
    description length instead of an exact size.
    """
    if not isinstance(item, dict) or any(item.get(k) != v for k, v in _item_keys(index).items()):
        return False
    system_fields = {"_rid", "_self", "_etag", "_attachments", "_ts"}
    body = {key: value for key, value in item.items() if key not in system_fields}
    expected = create_seed_item(index)
    if not _same_shape(body, expected):
        return False
    # The description repeats an ISO timestamp up to six times, with optional microseconds.
    return abs(len(body.get("description", "")) - len(expected.get("description", ""))) <= 6 * len(".000000")


def get_existing_random_item():
    item = create_random_item()
    item.update(get_existing_random_keys())
    return item


def create_random_item():
    if WORKLOAD_DOC_PROFILE == "orders":
        suffix = str(uuid.uuid4())
        if WORKLOAD_ITEM_NAMESPACE:
            suffix = f"{WORKLOAD_ITEM_NAMESPACE}-{suffix}"
        return {
            **_item_keys(suffix), "countryCode": "US",
            "quantity": random.randint(1, 10), "status": "Pending",
        }
    # "default" serializes to about 732 bytes of JSON (a single fixed flat shape).
    # "large" grows the body and adds nested objects/arrays (about 4,670 bytes,
    # roughly 6.4x the default) so a run can check whether conclusions hold for a
    # bigger, deeper document. Selected by WORKLOAD_DOC_PROFILE. Both sizes are
    # means over 200,000 generated documents; individual documents vary by a byte
    # or two because the random integer fields differ in digit count.
    paragraph1 = (
        "Lorem ipsum dolor sit amet, consectetur adipiscing elit. "
        "Sed do eiusmod tempor incididunt ut labore et dolore magna aliqua. "
        "Ut enim ad minim veniam, quis nostrud exercitation ullamco laboris nisi ut aliquip ex ea commodo consequat. "
        f"Random ID: {uuid.uuid4()}"
    )
    paragraph2 = (
        "Duis aute irure dolor in reprehenderit in voluptate velit esse cillum dolore eu fugiat nulla pariatur. "
        "Excepteur sint occaecat cupidatat non proident, sunt in culpa qui officia deserunt mollit anim id est laborum. "
        f" Timestamp: {datetime.now(timezone.utc).replace(tzinfo=None).isoformat()}"
    )
    item = {
        "id": "test-" + str(uuid.uuid4()),
        "pk": "pk-" + str(uuid.uuid4()),
        "value": random.randint(1, 1000000000),
        "timestamp": datetime.now(timezone.utc).replace(tzinfo=None).isoformat() + "Z",
        "flag": random.choice([True, False]),
        "description": paragraph1 + "\n\n" + paragraph2,
    }
    if WORKLOAD_DOC_PROFILE in ("large", "nested"):
        filler = (paragraph1 + " " + paragraph2) * 6
        item["description"] = filler
        item["details"] = {
            "attributes": {f"k{i}": i for i in range(20)},
            "tags": [f"tag-{i}" for i in range(20)],
            "nested": {"level2": {"level3": {"note": filler[:512]}}},
        }
        item["history"] = [
            {"seq": i, "v": random.randint(1, 1000000000)} for i in range(10)
        ]
    return item


def _get_upsert_item(existing_item=None):
    # 10 percent of the time, create a new item instead of updating an existing one
    return create_random_item() if random.random() < 0.1 else (existing_item or get_existing_random_item)()


def _patch_operations():
    field, maximum = ("quantity", 10) if WORKLOAD_DOC_PROFILE == "orders" else ("value", 1000000000)
    return [{"op": "set", "path": f"/{field}", "value": random.randint(1, maximum)}]


def _query_item_args(item):
    field = "customerId" if WORKLOAD_DOC_PROFILE == "orders" else "pk"
    return {
        "query": f"SELECT * FROM c where c.id=@id and c.{field}=@{field}",
        "parameters": [
            {"name": "@id", "value": item["id"]},
            {"name": f"@{field}", "value": item[field]},
        ],
        "partition_key": item[PARTITION_KEY],
    }


# ---------------------------------------------------------------------------
# Sync operations
# ---------------------------------------------------------------------------

def upsert_item(container, excluded_locations, num_upserts, stats=None):
    extra = _extra_kwargs(excluded_locations)
    for _ in range(num_upserts):
        item = _get_upsert_item()
        _timed_call(
            "UpsertItem", stats,
            container.upsert_item, item, etag=None, match_condition=None, **extra,
        )


def read_item(container, excluded_locations, num_reads, stats=None):
    extra = _extra_kwargs(excluded_locations)
    for _ in range(num_reads):
        item = get_existing_random_keys()
        _timed_call(
            "ReadItem", stats,
            container.read_item, item["id"], item[PARTITION_KEY],
            etag=None, match_condition=None, **extra,
        )


def create_item(container, excluded_locations, num_creates, stats=None):
    extra = _extra_kwargs(excluded_locations)
    for _ in range(num_creates):
        item = create_random_item()
        _timed_call("CreateItem", stats, container.create_item, item, **extra)
        # Delete the new item again (not timed) so the container does not grow
        # without bound over a long run.
        try:
            container.delete_item(item["id"], item[PARTITION_KEY], **extra)
        except Exception as e:
            # A failed cleanup delete leaves synthetic documents behind and can
            # contaminate later runs on shared containers, so surface it explicitly.
            _record_error(stats, "CreateItemCleanUpFailure", e)


def replace_item(container, excluded_locations, num_replaces, stats=None):
    extra = _extra_kwargs(excluded_locations)
    for _ in range(num_replaces):
        item = get_existing_random_item()
        _timed_call("ReplaceItem", stats, container.replace_item, item["id"], item, **extra)


def delete_item(container, excluded_locations, num_deletes, stats=None):
    extra = _extra_kwargs(excluded_locations)
    for _ in range(num_deletes):
        item = create_random_item()
        # Create the item first (not timed) so each delete has something to remove.
        try:
            container.create_item(item, **extra)
        except Exception as exc:
            _record_error(stats, "DeleteItemSetUpFailure", exc)
            continue
        _timed_call("DeleteItem", stats, container.delete_item, item["id"], item[PARTITION_KEY], **extra)


def patch_item(container, excluded_locations, num_patches, stats=None):
    extra = _extra_kwargs(excluded_locations)
    for _ in range(num_patches):
        item = get_existing_random_keys()
        operations = _patch_operations()
        _timed_call(
            "PatchItem", stats,
            container.patch_item, item["id"], item[PARTITION_KEY], operations, **extra,
        )


def query_items(container, excluded_locations, num_queries, stats=None):
    extra = _extra_kwargs(excluded_locations)
    for _ in range(num_queries):
        random_item = get_existing_random_keys()

        def _do_query(ri=random_item, **call_kwargs):
            results = container.query_items(
                **_query_item_args(ri),
                **call_kwargs,
                **extra,
            )
            return [item for item in results]

        _timed_call("QueryItems", stats, _do_query)


# ---------------------------------------------------------------------------
# Async operations
# ---------------------------------------------------------------------------

async def upsert_item_concurrently(container, excluded_locations, num_upserts, stats=None):
    extra = _extra_kwargs(excluded_locations)
    tasks = []
    for _ in range(num_upserts):
        item = _get_upsert_item()
        tasks.append(_timed_call_async(
            "UpsertItem", stats,
            container.upsert_item, item, etag=None, match_condition=None, **extra,
        ))
    await asyncio.gather(*tasks)


async def read_item_concurrently(container, excluded_locations, num_reads, stats=None):
    extra = _extra_kwargs(excluded_locations)
    tasks = []
    for _ in range(num_reads):
        item = get_existing_random_keys()
        tasks.append(_timed_call_async(
            "ReadItem", stats,
            container.read_item, item["id"], item[PARTITION_KEY],
            etag=None, match_condition=None, **extra,
        ))
    await asyncio.gather(*tasks)


async def create_item_concurrently(container, excluded_locations, num_creates, stats=None):
    extra = _extra_kwargs(excluded_locations)
    created = []
    tasks = []
    for _ in range(num_creates):
        item = create_random_item()
        created.append(item)
        tasks.append(_timed_call_async("CreateItem", stats, container.create_item, item, **extra))
    await asyncio.gather(*tasks)
    # Delete the new items again (not timed) so the container does not grow
    # without bound over a long run.
    cleanup = [container.delete_item(it["id"], it[PARTITION_KEY], **extra) for it in created]
    cleanup_results = await asyncio.gather(*cleanup, return_exceptions=True)
    for err in cleanup_results:
        if isinstance(err, Exception):
            _record_error(stats, "CreateItemCleanUpFailure", err)


async def replace_item_concurrently(container, excluded_locations, num_replaces, stats=None):
    extra = _extra_kwargs(excluded_locations)
    tasks = []
    for _ in range(num_replaces):
        item = get_existing_random_item()
        tasks.append(
            _timed_call_async("ReplaceItem", stats, container.replace_item, item["id"], item, **extra)
        )
    await asyncio.gather(*tasks)


async def delete_item_concurrently(container, excluded_locations, num_deletes, stats=None):
    extra = _extra_kwargs(excluded_locations)
    items = [create_random_item() for _ in range(num_deletes)]
    # Create the items first (not timed) so each delete has something to remove.
    setup = [container.create_item(it, **extra) for it in items]
    setup_results = await asyncio.gather(*setup, return_exceptions=True)
    ready = []
    for item, result in zip(items, setup_results):
        if isinstance(result, BaseException):
            _record_error(stats, "DeleteItemSetUpFailure", result)
        else:
            ready.append(item)
    tasks = [
        _timed_call_async(
            "DeleteItem", stats, container.delete_item, it["id"], it[PARTITION_KEY], **extra
        )
        for it in ready
    ]
    await asyncio.gather(*tasks)


async def patch_item_concurrently(container, excluded_locations, num_patches, stats=None):
    extra = _extra_kwargs(excluded_locations)
    tasks = []
    for _ in range(num_patches):
        item = get_existing_random_keys()
        operations = _patch_operations()
        tasks.append(
            _timed_call_async(
                "PatchItem", stats,
                container.patch_item, item["id"], item[PARTITION_KEY], operations, **extra,
            )
        )
    await asyncio.gather(*tasks)


async def query_items_concurrently(container, excluded_locations, num_queries, stats=None):
    extra = _extra_kwargs(excluded_locations)
    tasks = []
    for _ in range(num_queries):
        random_item = get_existing_random_keys()

        async def _do_query(ri=random_item, **call_kwargs):
            results = container.query_items(
                **_query_item_args(ri),
                **call_kwargs,
                **extra,
            )
            return [item async for item in results]

        tasks.append(_timed_call_async("QueryItems", stats, _do_query))
    await asyncio.gather(*tasks)


# ---------------------------------------------------------------------------
# Blended (mixed) traffic — one process issues a weighted mix of operations
# ---------------------------------------------------------------------------

_ASYNC_OP_FUNCS = {
    "read": read_item_concurrently,
    "create": create_item_concurrently,
    "upsert": upsert_item_concurrently,
    "replace": replace_item_concurrently,
    "delete": delete_item_concurrently,
    "patch": patch_item_concurrently,
}


def _mix_counts(weights, concurrency):
    """Sample the requested mix without permanently rounding rare operations away."""
    if (concurrency <= 0 or not weights or
            any(op not in _ASYNC_OP_FUNCS or not math.isfinite(w) or w <= 0 for op, w in weights.items())):
        raise ValueError("Mixed load requires supported operations, positive weights and concurrency")
    return dict(Counter(random.choices(list(weights), weights=list(weights.values()), k=concurrency)))


async def mixed_wave_concurrently(container, excluded_locations, concurrency, weights, stats=None):
    """One blended wave: issue ``concurrency`` operations split across ``weights``,
    all in flight together, so a process models realistic mixed traffic instead of
    one operation type at a time. Each op keeps its own label, so per-op AND pooled
    (blended) percentiles are both available from the stored rows.
    """
    counts = _mix_counts(weights, concurrency)
    if not counts:
        return
    await asyncio.gather(
        *[_ASYNC_OP_FUNCS[op](container, excluded_locations, n, stats)
          for op, n in counts.items()],
    )


# ---------------------------------------------------------------------------
# Event-loop lag monitor (async)
# ---------------------------------------------------------------------------

async def _loop_lag_monitor(stats, interval_s=0.05):
    """Sample event-loop scheduling delay and feed the worst per-window into stats.

    Sleeps ``interval_s`` then measures how much longer than that the wake-up took.
    That excess is time the loop thread was busy and could not service the timer on
    schedule. A large value does not identify whether SDK or other work caused it. Runs
    until cancelled; a no-op when there is no ``stats`` to record into.
    """
    if stats is None:
        return
    loop = asyncio.get_running_loop()
    try:
        while True:
            t0 = loop.time()
            await asyncio.sleep(interval_s)
            lag_ms = max(0.0, (loop.time() - t0 - interval_s) * 1000.0)
            stats.record_loop_lag(lag_ms)
    except asyncio.CancelledError:
        return


# ---------------------------------------------------------------------------
# Fixed-rate (constant-arrival) async driver
# ---------------------------------------------------------------------------
#
# The default driver uses send-and-wait: it fires a wave and waits for it before the
# next. When the system stalls it stops issuing requests, so the stall is under-
# sampled and the measured tail looks better than a real client would see. This
# driver issues at a fixed rate and times each operation from its intended start,
# so time spent waiting to be issued lands in the latency. The default builder
# supports only the single-call point ops on the seeded items; bounded measurements
# pass their own builder so create and delete can be paced on owned items.

_FIXED_RATE_SUPPORTED = ("read", "upsert", "replace", "patch")


def _build_fixed_rate_call(container, op, extra):
    """Return ``(op_label, fn, args, kwargs)`` for ONE operation of kind ``op``."""
    if op == "read":
        item = get_existing_random_keys()
        return (
            "ReadItem", container.read_item,
            (item["id"], item[PARTITION_KEY]),
            dict(etag=None, match_condition=None, **extra),
        )
    if op == "upsert":
        item = _get_upsert_item()
        return (
            "UpsertItem", container.upsert_item, (item,),
            dict(etag=None, match_condition=None, **extra),
        )
    if op == "replace":
        item = get_existing_random_item()
        return ("ReplaceItem", container.replace_item, (item["id"], item), dict(extra))
    if op == "patch":
        item = get_existing_random_keys()
        operations = _patch_operations()
        return (
            "PatchItem", container.patch_item,
            (item["id"], item[PARTITION_KEY], operations), dict(extra),
        )
    raise ValueError(
        "Fixed-rate mode (WORKLOAD_ARRIVAL_RATE>0) supports only "
        f"{_FIXED_RATE_SUPPORTED}; got {op!r}. Run create/delete with send-and-wait."
    )


async def _fixed_rate_call_async(op_name, stats, scheduled_ns, fn, *args, **kwargs):
    """Record pre-call delay, SDK-call duration and total duration by outcome."""
    trace = getattr(stats, "read_trace", None) if op_name == "ReadItem" else None
    if trace is not None:
        state, token = trace.begin(scheduled_ns, kwargs)
    end_ns = None
    call_start_ns = time.perf_counter_ns()
    delay_ms = (call_start_ns - scheduled_ns) / 1_000_000
    if trace is not None:
        state["sdk_start_ns"] = call_start_ns
    try:
        try:
            result = await fn(*args, **kwargs)
        except Exception as e:
            end_ns = time.perf_counter_ns()
            if trace is not None:
                state.update(outcome="error", exception_type=type(e).__name__,
                             status_code=getattr(e, "status_code", None))
            _record_error(stats, op_name, e, delay_before_call_ms=delay_ms,
                          sdk_call_ms=(end_ns - call_start_ns) / 1_000_000)
            return None
        end_ns = time.perf_counter_ns()
        if trace is not None:
            state["outcome"] = "success"
        if stats is not None:
            stats.record(op_name, (end_ns - scheduled_ns) / 1_000_000,
                         delay_before_call_ms=delay_ms,
                         sdk_call_ms=(end_ns - call_start_ns) / 1_000_000)
        _record_response_charge(op_name, stats, result)
        if trace is not None:
            trace.record_result(state, result)
        return result
    finally:
        if trace is not None:
            state["sdk_end_ns"] = end_ns if end_ns is not None else time.perf_counter_ns()
            trace.finish(state, token)


async def _wait_for_launch_slot(slots, stop_event):
    """Acquire capacity, or stop without leaving a pending slot acquisition."""
    if stop_event is None:
        await slots.acquire()
        return True
    acquire = asyncio.create_task(slots.acquire())
    stopped = asyncio.create_task(stop_event.wait())
    accepted = False
    try:
        await asyncio.wait((acquire, stopped), return_when=asyncio.FIRST_COMPLETED)
        accepted = acquire.done() and not stop_event.is_set()
        return accepted
    finally:
        for task in (acquire, stopped):
            if not task.done():
                task.cancel()
        await asyncio.gather(acquire, stopped, return_exceptions=True)
        if not accepted and not acquire.cancelled() and acquire.exception() is None:
            slots.release()


async def run_fixed_rate(container, excluded_locations, stats, ops, rate, max_inflight, stop_event=None,
                         build_call=None, window_ns=None):
    """Constant-arrival async driver. Fires ``ops`` round-robin at ``rate`` ops/sec
    without waiting for each wave, timing each from its intended start. Runs until
    ``stop_event`` is set or the task is cancelled; a semaphore bounds in-flight
    work so a stall cannot run the process out of memory. On stop it drains the
    in-flight tasks so their latencies are recorded and the client closes cleanly.
    ``build_call(op)`` replaces the default builder; bounded measurements use it to
    pace any point operation on items they own. An exception from it stops the run.
    ``window_ns`` bounds starts to a planned [start, stop) on the perf_counter_ns
    clock, even if the event loop runs its stop callback late.
    """
    op_list = sorted(ops)
    weights = None
    if WORKLOAD_MIX:
        op_list = sorted(WORKLOAD_MIX)
        weights = [WORKLOAD_MIX[op] for op in op_list]
    if not op_list:
        raise ValueError("Fixed-rate load needs at least one operation")
    if not math.isfinite(rate) or not rate > 0 or max_inflight <= 0:
        raise ValueError("Fixed-rate load needs a positive rate and in-flight limit")
    for o in op_list:
        if build_call is None and o not in _FIXED_RATE_SUPPORTED:
            raise ValueError(
                "Fixed-rate mode supports only "
                f"{_FIXED_RATE_SUPPORTED}; got {o!r}. Run create/delete with send-and-wait."
            )
    extra = _extra_kwargs(excluded_locations)
    sem = asyncio.Semaphore(max_inflight)
    # Round each offset, not the interval: 70/s must have exactly 70 slots in one second.
    numerator, denominator = rate.as_integer_ratio()
    period = 1_000_000_000 * denominator
    loop = asyncio.get_running_loop()
    start_ns, deadline_ns = window_ns if window_ns is not None else (time.perf_counter_ns(), None)
    seq = 0
    launched = 0
    inflight = set()
    fatal_error = None
    limit_wait_count = 0
    limit_wait_ns = 0
    active = 0
    peak_active = 0

    async def _one(op_label, scheduled_ns, fn, args, kwargs):
        nonlocal fatal_error, active, peak_active, launched
        # The event loop may stall between create_task and the first task step.
        if deadline_ns is not None and time.perf_counter_ns() >= deadline_ns:
            sem.release()
            return
        active += 1
        peak_active = max(peak_active, active)
        launched += 1
        try:
            await _fixed_rate_call_async(op_label, stats, scheduled_ns, fn, *args, **kwargs)
        except Exception as exc:
            fatal_error = exc
            if stop_event is not None:
                stop_event.set()
        finally:
            active -= 1
            sem.release()

    try:
        while fatal_error is None and (stop_event is None or not stop_event.is_set()):
            scheduled_ns = start_ns + seq * period // numerator
            now_ns = time.perf_counter_ns()
            if deadline_ns is not None and now_ns >= deadline_ns:
                break
            if scheduled_ns > now_ns:
                wake_ns = min(scheduled_ns, deadline_ns) if deadline_ns is not None else scheduled_ns
                delay = (wake_ns - now_ns) / 1_000_000_000
                if stop_event is None:
                    await asyncio.sleep(delay)
                else:
                    try:
                        await asyncio.wait_for(stop_event.wait(), timeout=delay)
                        break
                    except asyncio.TimeoutError:
                        pass
                # Event-loop timers can wake early. Recheck the clock before launching this slot.
                continue
            if deadline_ns is not None and (scheduled_ns >= deadline_ns or time.perf_counter_ns() >= deadline_ns):
                break
            op = (random.choices(op_list, weights=weights, k=1)[0]
                  if weights else op_list[seq % len(op_list)])
            op_label, fn, args, kwargs = (build_call(op) if build_call is not None
                                          else _build_fixed_rate_call(container, op, extra))
            if sem.locked():
                limit_wait_count += 1
                wait_start_ns = time.perf_counter_ns()
                try:
                    acquired = await _wait_for_launch_slot(sem, stop_event)
                finally:
                    limit_wait_ns += time.perf_counter_ns() - wait_start_ns
                if not acquired:
                    break
            else:
                await sem.acquire()
            if ((stop_event is not None and stop_event.is_set())
                    or (deadline_ns is not None and time.perf_counter_ns() >= deadline_ns)):
                sem.release()
                break
            task = loop.create_task(_one(op_label, scheduled_ns, fn, args, kwargs))
            inflight.add(task)
            task.add_done_callback(inflight.discard)
            seq += 1
    except asyncio.CancelledError:
        raise
    finally:
        scheduling_end_ns = deadline_ns if deadline_ns is not None else time.perf_counter_ns()
        duration_ns = max(0, scheduling_end_ns - start_ns)
        # Count starts in [start, scheduling stop), excluding the drain period.
        scheduled_count = (duration_ns * numerator + period - 1) // period
        if deadline_ns is None:
            scheduled_count = max(seq, scheduled_count)
        # Finish launched calls even if reporting later rejects the schedule.
        if inflight:
            await asyncio.gather(*inflight)
        if fatal_error is not None:
            raise RuntimeError("Fixed-rate workload instrumentation failed") from fatal_error
        if stats is not None:
            stats.record_schedule({
                "schedule_id": str(uuid.uuid4()),
                "rate": rate,
                "max_inflight": max_inflight,
                "peak_inflight": peak_active,
                "scheduled_count": scheduled_count,
                "launched_count": launched,
                "not_launched_count": scheduled_count - launched,
                "limit_wait_count": limit_wait_count,
                "limit_wait_ms": limit_wait_ns / 1_000_000,
                "scheduling_seconds": duration_ns / 1_000_000_000,
            })


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

def create_logger(file_name):
    logger = logging.getLogger()
    if APP_INSIGHTS_CONNECTION_STRING:
        from azure.monitor.opentelemetry import configure_azure_monitor
        configure_azure_monitor(
            logger_name="azure.cosmos",
            connection_string=APP_INSIGHTS_CONNECTION_STRING,
        )
    prefix = os.path.splitext(file_name)[0] + "-" + str(os.getpid())
    handler = RotatingFileHandler(
        "log-" + get_user_agent(prefix) + ".log",
        maxBytes=1024 * 1024 * 10,  # 10 mb
        backupCount=5,
    )
    logger.setLevel(LOG_LEVEL)
    workload_logger_filter = WorkloadLoggerFilter()
    handler.addFilter(workload_logger_filter)
    logger.addHandler(handler)
    # Cell launchers capture stderr; keep harness failures visible there too.
    console = logging.StreamHandler()
    console.setLevel(logging.WARNING)
    logger.addHandler(console)
    return prefix, logger


def create_inner_logger(file_name="internal_logger_tues"):
    logger = logging.getLogger("internal_requests")
    handler = RotatingFileHandler(
        "log-" + file_name + ".log",
        maxBytes=1024 * 1024 * 10,  # 10 mb
        backupCount=5,
    )
    logger.setLevel(LOG_LEVEL)
    logger.addHandler(handler)


class WorkloadLoggerFilter(logging.Filter):
    def filter(self, record):
        if record.msg:
            if isinstance(record.msg, str):
                request_url_index = record.msg.find("Request URL:")
                response_status_index = record.msg.find("Response status:")
                if request_url_index == -1 and response_status_index == -1:
                    return True
        if all(hasattr(record, attr) for attr in _REQUIRED_ATTRIBUTES):
            if (
                record.resource_type == "databaseaccount"
                and record.verb == "GET"
                and record.operation_type == "Read"
            ):
                return True
            if record.status_code >= 400 and not (
                record.status_code in _NOISY_ERRORS
                and record.sub_status_code in _NOISY_SUB_STATUS_CODES
            ):
                return True
            if record.duration >= 1000:
                return True
        return False
