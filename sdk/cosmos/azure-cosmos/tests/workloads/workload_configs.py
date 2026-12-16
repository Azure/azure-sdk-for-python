# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
# All configuration is driven by environment variables with sensible defaults.
import logging
import math
import os
import re

from azure.identity import DefaultAzureCredential
from workload_config_helpers import configured_driver_ppcb, manage_client_lifecycle


def _parse_region_list(env_var_name):
    value = os.environ.get(env_var_name, "")
    return (
        [region.strip() for region in value.split(",") if region.strip()]
        if value
        else []
    )


def _safe_float(value, default):
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"Workload setting must be finite, got {value!r}")
    return result


def _safe_int(value, default):
    return int(value)


# Names exported by ``from workload_configs import *`` (keeps stdlib modules and
# DefaultAzureCredential from leaking into importers).
__all__ = [
    "PREFERRED_LOCATIONS",
    "CLIENT_EXCLUDED_LOCATIONS",
    "REQUEST_EXCLUDED_LOCATIONS",
    "COSMOS_URI",
    "COSMOS_KEY",
    "COSMOS_CREDENTIAL",
    "COSMOS_CONTAINER",
    "COSMOS_DATABASE",
    "USER_AGENT_PREFIX",
    "LOG_LEVEL",
    "ENABLE_DIAGNOSTICS_LOGGING",
    "APP_INSIGHTS_CONNECTION_STRING",
    "CIRCUIT_BREAKER_ENABLED",
    "USE_MULTIPLE_WRITABLE_LOCATIONS",
    "CONCURRENT_REQUESTS",
    "CONCURRENT_QUERIES",
    "WORKLOAD_NUM_CLIENTS",
    "PARTITION_KEY",
    "MAX_ITEM_INDEX",
    "REQUEST_TIMEOUT",
    "WORKLOAD_OPERATIONS",
    "WORKLOAD_USE_PROXY",
    "WORKLOAD_USE_SYNC",
    "WORKLOAD_ARRIVAL_RATE",
    "WORKLOAD_MAX_INFLIGHT",
    "WORKLOAD_GC_FREEZE",
    "WORKLOAD_LOOP_LAG_MONITOR",
    "WORKLOAD_MANAGE_CLIENT_LIFECYCLE",
    "WORKLOAD_MIX",
    "WORKLOAD_DOC_PROFILE",
    "WORKLOAD_ITEM_NAMESPACE",
    "WORKLOAD_READ_MEASUREMENT_SECONDS",
    "WORKLOAD_MEASUREMENT_SECONDS",
    "WORKLOAD_MEASUREMENT_MANIFEST",
    "WORKLOAD_DELETE_ITEM_COUNT",
    "WORKLOAD_MAINTENANCE_CONCURRENCY",
    "WORKLOAD_OWNED_INVENTORY",
    "WORKLOAD_QUERY_MANIFEST",
    "WORKLOAD_QUERY_SCENARIO",
    "WORKLOAD_DELETE_POOL_SEAL",
    "WORKLOAD_OP_TIMING_FILE",
    "WORKLOAD_POOL_GC_CHECK",
    "WORKLOAD_OP_DETAIL",
]


PREFERRED_LOCATIONS = _parse_region_list("COSMOS_PREFERRED_LOCATIONS")
CLIENT_EXCLUDED_LOCATIONS = _parse_region_list("COSMOS_CLIENT_EXCLUDED_LOCATIONS")
REQUEST_EXCLUDED_LOCATIONS = _parse_region_list("COSMOS_REQUEST_EXCLUDED_LOCATIONS")
COSMOS_URI = os.environ.get("COSMOS_URI", "")
COSMOS_KEY = os.environ.get("COSMOS_KEY", "")
COSMOS_CREDENTIAL = COSMOS_KEY if COSMOS_KEY else DefaultAzureCredential()
COSMOS_CONTAINER = os.environ.get("COSMOS_CONTAINER", "scale_cont")
COSMOS_DATABASE = os.environ.get("COSMOS_DATABASE", "scale_db")
USER_AGENT_PREFIX = os.environ.get("COSMOS_USER_AGENT_PREFIX", "")
# Quiet by default. DEBUG makes the SDK and harness log heavily, adding CPU and
# file-I/O cost that skews a perf comparison. Use DEBUG only when debugging.
LOG_LEVEL = getattr(logging, os.environ.get("COSMOS_LOG_LEVEL", "WARNING"), logging.WARNING)
# Per-request diagnostics logging. Off by default: when on, the SDK writes a
# record for every request, adding CPU and file-I/O cost that skews a perf run.
# RU comes from the result row and 429s from the error count, so a perf run does
# not need this. Turn it on only for debugging.
ENABLE_DIAGNOSTICS_LOGGING = (
    os.environ.get("COSMOS_ENABLE_DIAGNOSTICS_LOGGING", "false").lower() == "true"
)
# "on" (default) records RU and server time per call from each response's headers.
# "off" measures an application that does not read them: RU and server time are
# then unavailable (reported as nan / n/a, never as zero). The name is kept from
# when this setting installed a response_hook, so old results still compare.
RESPONSE_HOOK = os.environ.get("WORKLOAD_RESPONSE_HOOK", "on").strip().lower()
if RESPONSE_HOOK not in ("on", "off"):
    raise ValueError(f"WORKLOAD_RESPONSE_HOOK must be 'on' or 'off', got {RESPONSE_HOOK!r}")
APP_INSIGHTS_CONNECTION_STRING = os.environ.get("APP_INSIGHTS_CONNECTION_STRING", "")
CIRCUIT_BREAKER_ENABLED = configured_driver_ppcb()
USE_MULTIPLE_WRITABLE_LOCATIONS = (
    os.environ.get("COSMOS_USE_MULTIPLE_WRITABLE_LOCATIONS", "false").lower() == "true"
)
if USE_MULTIPLE_WRITABLE_LOCATIONS:
    raise ValueError("COSMOS_USE_MULTIPLE_WRITABLE_LOCATIONS is unsupported; the client uses account settings")
CONCURRENT_REQUESTS = _safe_int(os.environ.get("COSMOS_CONCURRENT_REQUESTS", "100"), 100)
CONCURRENT_QUERIES = _safe_int(os.environ.get("COSMOS_CONCURRENT_QUERIES", "2"), 2)
WORKLOAD_NUM_CLIENTS = _safe_int(os.environ.get("WORKLOAD_NUM_CLIENTS", "1"), 1)
PARTITION_KEY = os.environ.get("COSMOS_PARTITION_KEY", "id")
# Inclusive highest suffix used by seeded item ids. For example, 1000 means the
# workload uses suffixes 0 through 1000, so setup must create 1001 items.
MAX_ITEM_INDEX = int(os.environ.get("COSMOS_MAX_ITEM_INDEX", "10000"))

# Timeout setting passed by workload call sites when positive; nonpositive values
# leave it unspecified. Supported values and budget scope depend on the operation.
# This parser does not clamp subsecond values or establish equivalent backend
# defaults. Match timeout policy as well as load when interpreting comparisons.
REQUEST_TIMEOUT = _safe_float(os.environ.get("COSMOS_REQUEST_TIMEOUT", "0"), 0.0)

# WORKLOAD_OPERATIONS picks which operations the loop runs: any subset of the six
# point operations, plus "query". Comma-separated, case-insensitive. "write" is
# an alias for "upsert".
_VALID_OPERATIONS = {"read", "create", "upsert", "replace", "delete", "patch", "query"}
_OPERATION_ALIASES = {"write": "upsert"}
_raw_operations = [
    op.strip().lower()
    for op in os.environ.get(
        "WORKLOAD_OPERATIONS", "read,create,upsert,replace,delete,patch"
    ).split(",")
    if op.strip()
]
WORKLOAD_OPERATIONS = frozenset(
    _OPERATION_ALIASES.get(op, op) for op in _raw_operations
)
_unknown_ops = WORKLOAD_OPERATIONS - _VALID_OPERATIONS
if _unknown_ops:
    raise ValueError(
        f"Unknown WORKLOAD_OPERATIONS: {_unknown_ops}. Valid: {sorted(_VALID_OPERATIONS)} "
        f"(plus 'write' as an alias for 'upsert')."
    )
WORKLOAD_USE_PROXY = os.environ.get("WORKLOAD_USE_PROXY", "false").lower() == "true"
if WORKLOAD_USE_PROXY:
    raise ValueError("WORKLOAD_USE_PROXY requires a custom aiohttp transport, which the client does not support")
WORKLOAD_USE_SYNC = os.environ.get("WORKLOAD_USE_SYNC", "false").lower() == "true"

# Fixed-rate arrival rate (ops/sec). Default 0 uses the send-and-wait wave driver.
# When > 0, the async driver fires operations at this fixed rate without waiting
# for each wave, and times each from its intended start, so the tail includes
# time a request waited to be issued. Async path only.
WORKLOAD_ARRIVAL_RATE = _safe_float(os.environ.get("WORKLOAD_ARRIVAL_RATE", "0"), 0.0)
# Cap on in-flight operations in fixed-rate mode, so a stalled service cannot grow
# the backlog without bound and run the generator out of memory. The backlog still
# shows up as rising latency; this only bounds memory.
WORKLOAD_MAX_INFLIGHT = _safe_int(os.environ.get("WORKLOAD_MAX_INFLIGHT", "10000"), 10000)

# Freeze the garbage collector after warmup (gc.freeze stops existing objects from
# being rescanned). Default off. Turn on to keep GC pauses out of the latency
# tail; leave off to measure the SDK as it really runs.
WORKLOAD_GC_FREEZE = os.environ.get("WORKLOAD_GC_FREEZE", "false").lower() == "true"

# Event-loop lag monitor (async only). Default on: a background task samples how
# late the loop services a timer and reports the worst value per window as
# loop_lag_max_ms, so a saturated loop is visible. Set false to disable.
WORKLOAD_LOOP_LAG_MONITOR = (
    os.environ.get("WORKLOAD_LOOP_LAG_MONITOR", "true").lower() == "true"
)

# Manage both client entry setup and exit cleanup unless explicitly disabled.
WORKLOAD_MANAGE_CLIENT_LIFECYCLE = manage_client_lifecycle()
WORKLOAD_READ_MEASUREMENT_SECONDS = _safe_float(
    os.environ.get("WORKLOAD_READ_MEASUREMENT_SECONDS", "0"), 0.0
)
WORKLOAD_MEASUREMENT_SECONDS = _safe_float(
    os.environ.get("WORKLOAD_MEASUREMENT_SECONDS", "0"), 0.0
)
WORKLOAD_MEASUREMENT_MANIFEST = os.environ.get("WORKLOAD_MEASUREMENT_MANIFEST", "")
WORKLOAD_DELETE_ITEM_COUNT = int(os.environ.get("WORKLOAD_DELETE_ITEM_COUNT", "0"))
WORKLOAD_MAINTENANCE_CONCURRENCY = int(os.environ.get("WORKLOAD_MAINTENANCE_CONCURRENCY", "1"))
if WORKLOAD_MAINTENANCE_CONCURRENCY < 1:
    raise ValueError("WORKLOAD_MAINTENANCE_CONCURRENCY must be positive")
if WORKLOAD_MAINTENANCE_CONCURRENCY != 1 and not (
    len(WORKLOAD_OPERATIONS) == 1 and WORKLOAD_OPERATIONS <= {"create", "upsert", "replace", "patch", "delete"}
):
    raise ValueError("Concurrent owned maintenance is supported only for one bounded write operation")
# query: the workload checks and sweeps its namespace with a core-python query.
# external: profiling_owned_items.py does that before and after the run, and the
# workload deletes only the IDs it prepared or sent, so it never queries.
WORKLOAD_OWNED_INVENTORY = os.environ.get("WORKLOAD_OWNED_INVENTORY", "query")
if WORKLOAD_OWNED_INVENTORY not in ("query", "external"):
    raise ValueError("WORKLOAD_OWNED_INVENTORY must be query or external")
WORKLOAD_QUERY_MANIFEST = os.environ.get("WORKLOAD_QUERY_MANIFEST", "")
WORKLOAD_QUERY_SCENARIO = os.environ.get("WORKLOAD_QUERY_SCENARIO", "")
# Bounded delete only: keep the prepared IDs as one tuple and skip the membership set
# (only upsert reads it), so full garbage collections do not walk every pooled ID.
WORKLOAD_DELETE_POOL_SEAL = os.environ.get("WORKLOAD_DELETE_POOL_SEAL", "false").lower() == "true"
# Bounded point operations: write each measured call's start and end
# (time.perf_counter_ns) to this file, for matching calls to GC pauses.
WORKLOAD_OP_TIMING_FILE = os.environ.get("WORKLOAD_OP_TIMING_FILE", "")
# Verification only: run one full collection before measurement and record whether
# the prepared pool is still tracked by the garbage collector. Changes timing.
WORKLOAD_POOL_GC_CHECK = os.environ.get("WORKLOAD_POOL_GC_CHECK", "false").lower() == "true"
# With WORKLOAD_OP_TIMING_FILE: also record each measured call's service-reported
# duration, driver duration, attempt count and activity ID in <file>.detail.
WORKLOAD_OP_DETAIL = os.environ.get("WORKLOAD_OP_DETAIL", "false").lower() == "true"

# Blended traffic. WORKLOAD_MIX="read=70,create=10,upsert=10,replace=5,patch=5"
# makes one process issue a weighted BLEND of operations (a realistic app mix)
# instead of running each operation as its own phase, so a run can be gated on a
# single blended p99. Empty (default) keeps the per-operation phase behaviour.
# Weights are relative (need not sum to 100). "write" is an alias for "upsert";
# "query" is not part of a latency blend and is ignored if listed.
WORKLOAD_MIX = {}
_raw_mix = os.environ.get("WORKLOAD_MIX", "").strip()
if _raw_mix:
    for _pair in _raw_mix.split(","):
        _pair = _pair.strip()
        if not _pair:
            continue
        _k, _sep, _v = _pair.partition("=")
        _k = _OPERATION_ALIASES.get(_k.strip().lower(), _k.strip().lower())
        if not _sep:
            raise ValueError(f"WORKLOAD_MIX requires operation=weight, got {_pair!r}")
        _w = _safe_float(_v, 0.0)
        if _w < 0 or _k == "query":
            raise ValueError("WORKLOAD_MIX requires nonnegative point-operation weights")
        if _k not in _VALID_OPERATIONS:
            raise ValueError(
                f"Unknown op in WORKLOAD_MIX: {_k!r}. Valid: {sorted(_VALID_OPERATIONS)} "
                f"(plus 'write' as an alias for 'upsert')."
            )
        if _w > 0:
            WORKLOAD_MIX[_k] = WORKLOAD_MIX.get(_k, 0.0) + _w
    # "query" carries no latency target and is not runnable in a blended wave, so a
    # mix of only query (or only zero-weight entries) has nothing to run. Reject it
    # up front: otherwise the send-and-wait blended path would spin with no work and
    # record nothing.
    if _raw_mix and not any(_k != "query" for _k in WORKLOAD_MIX):
        raise ValueError(
            f"WORKLOAD_MIX={_raw_mix!r} has no runnable operation (only 'query' or "
            f"zero weights). Include at least one of read/create/upsert/replace/"
            f"delete/patch with a positive weight."
        )

# Document size/shape profile for GENERATED item bodies (create/upsert/replace/
# patch). "large" has nested objects and arrays; "nested" is an alias for it.
# "orders" uses matching order/customer suffixes and the /id partition key.
# Actual serialized sizes depend on generated values. Reads return whatever already
# exists in the container, so a read-side size test needs the container seeded
# with that profile separately.
WORKLOAD_DOC_PROFILE = os.environ.get("WORKLOAD_DOC_PROFILE", "default").strip().lower()
_VALID_DOC_PROFILES = {"default", "large", "nested", "orders"}
if WORKLOAD_DOC_PROFILE not in _VALID_DOC_PROFILES:
    raise ValueError(
        "Unknown WORKLOAD_DOC_PROFILE: "
        f"{WORKLOAD_DOC_PROFILE!r}. Valid: {sorted(_VALID_DOC_PROFILES)}."
    )

for _name in ("CONCURRENT_REQUESTS", "CONCURRENT_QUERIES", "WORKLOAD_NUM_CLIENTS",
              "WORKLOAD_MAX_INFLIGHT"):
    if globals()[_name] <= 0:
        raise ValueError(f"{_name} must be positive")
if MAX_ITEM_INDEX < 0 or WORKLOAD_ARRIVAL_RATE < 0 or REQUEST_TIMEOUT < 0:
    raise ValueError("Item index, arrival rate and timeout must be nonnegative")
if REQUEST_TIMEOUT and not 1 <= REQUEST_TIMEOUT < 2**64:
    raise ValueError("COSMOS_REQUEST_TIMEOUT must be 0 (unset) or at least 1 and below 2**64 seconds")
if not WORKLOAD_OPERATIONS and not WORKLOAD_MIX:
    raise ValueError("Select at least one workload operation")
if PARTITION_KEY not in ("id", "pk") and not (
    PARTITION_KEY == "tenantId" and WORKLOAD_OPERATIONS == {"query"} and WORKLOAD_MEASUREMENT_SECONDS
):
    raise ValueError("The seeded workload supports COSMOS_PARTITION_KEY=id or pk")
if WORKLOAD_DOC_PROFILE == "orders" and PARTITION_KEY != "id":
    raise ValueError("The orders workload requires COSMOS_PARTITION_KEY=id")
WORKLOAD_ITEM_NAMESPACE = os.environ.get("WORKLOAD_ITEM_NAMESPACE", "")
if WORKLOAD_ITEM_NAMESPACE and (
    WORKLOAD_DOC_PROFILE != "orders"
    or not re.fullmatch(r"[0-9a-f]{32}", WORKLOAD_ITEM_NAMESPACE)
):
    raise ValueError("WORKLOAD_ITEM_NAMESPACE requires the orders profile and 32 lowercase hexadecimal characters")
if WORKLOAD_USE_SYNC and (WORKLOAD_ARRIVAL_RATE or WORKLOAD_NUM_CLIENTS != 1 or not WORKLOAD_MANAGE_CLIENT_LIFECYCLE):
    raise ValueError("Sync workloads require zero arrival rate, one client and explicit cleanup")
if WORKLOAD_ARRIVAL_RATE and not WORKLOAD_MEASUREMENT_SECONDS:
    _paced_ops = set(WORKLOAD_MIX) if WORKLOAD_MIX else WORKLOAD_OPERATIONS
    if not _paced_ops <= {"read", "upsert", "replace", "patch"}:
        raise ValueError("Fixed-rate workloads support only read, upsert, replace and patch")
if WORKLOAD_READ_MEASUREMENT_SECONDS < 0:
    raise ValueError("WORKLOAD_READ_MEASUREMENT_SECONDS must be nonnegative")
if WORKLOAD_READ_MEASUREMENT_SECONDS and (
    WORKLOAD_OPERATIONS != {"read"} or WORKLOAD_MIX or WORKLOAD_USE_SYNC
    or WORKLOAD_NUM_CLIENTS != 1 or CONCURRENT_REQUESTS != 1
    or WORKLOAD_ARRIVAL_RATE or not WORKLOAD_MANAGE_CLIENT_LIFECYCLE
):
    raise ValueError(
        "Bounded read measurements require async read-only, one client, one concurrent request, "
        "zero arrival rate, no proxy/mix, and managed client lifecycle"
    )
if WORKLOAD_MEASUREMENT_SECONDS < 0 or WORKLOAD_DELETE_ITEM_COUNT < 0:
    raise ValueError("Measurement duration and delete item count must be nonnegative")
if WORKLOAD_MEASUREMENT_SECONDS:
    if WORKLOAD_READ_MEASUREMENT_SECONDS:
        raise ValueError("Select WORKLOAD_MEASUREMENT_SECONDS or the read-only duration, not both")
    if any((
        len(WORKLOAD_OPERATIONS) != 1, WORKLOAD_MIX, WORKLOAD_USE_SYNC,
        WORKLOAD_NUM_CLIENTS != 1,
        WORKLOAD_ARRIVAL_RATE and CONCURRENT_REQUESTS != 1,
        not WORKLOAD_MANAGE_CLIENT_LIFECYCLE,
    )):
        raise ValueError(
            "Bounded measurements require one async operation, one client, no proxy/mix, managed client "
            "lifecycle, and either a fixed arrival rate or concurrent slots"
        )
    if WORKLOAD_OPERATIONS == {"query"} and any((
        not WORKLOAD_QUERY_MANIFEST, not WORKLOAD_QUERY_SCENARIO, CONCURRENT_QUERIES != 1,
        PARTITION_KEY != "tenantId", WORKLOAD_ITEM_NAMESPACE, WORKLOAD_MEASUREMENT_MANIFEST,
    )):
        raise ValueError(
            "Bounded queries require a query manifest/scenario, COSMOS_PARTITION_KEY=tenantId, "
            "COSMOS_CONCURRENT_QUERIES=1 and no write ownership settings"
        )
    if WORKLOAD_OPERATIONS not in ({"read"}, {"query"}) and (
        WORKLOAD_DOC_PROFILE != "orders" or not WORKLOAD_ITEM_NAMESPACE
        or not WORKLOAD_MEASUREMENT_MANIFEST
    ):
        raise ValueError("Bounded writes require the orders profile, an ownership namespace and its saved manifest")
    if "COSMOS_CONCURRENT_REQUESTS" not in os.environ:
        raise ValueError("Bounded measurements require an explicit COSMOS_CONCURRENT_REQUESTS")
    if WORKLOAD_OPERATIONS == {"delete"}:
        if WORKLOAD_DELETE_ITEM_COUNT < 3 + CONCURRENT_REQUESTS:
            raise ValueError("WORKLOAD_DELETE_ITEM_COUNT must cover three warm-up deletes and all concurrent requests")
        if WORKLOAD_ARRIVAL_RATE and WORKLOAD_DELETE_ITEM_COUNT < (
            3 + math.ceil(WORKLOAD_ARRIVAL_RATE * WORKLOAD_MEASUREMENT_SECONDS) + 1
        ):
            raise ValueError("WORKLOAD_DELETE_ITEM_COUNT must cover three warm-up deletes and every paced delete")
if (WORKLOAD_QUERY_MANIFEST or WORKLOAD_QUERY_SCENARIO) and (
    not WORKLOAD_MEASUREMENT_SECONDS or WORKLOAD_OPERATIONS != {"query"}
):
    raise ValueError("Query scenario settings require a bounded query-only workload")
for _name in ("WORKLOAD_USE_SYNC", "WORKLOAD_USE_PROXY",
              "WORKLOAD_GC_FREEZE", "WORKLOAD_LOOP_LAG_MONITOR",
              "COSMOS_ENABLE_DIAGNOSTICS_LOGGING", "COSMOS_USE_MULTIPLE_WRITABLE_LOCATIONS"):
    if os.environ.get(_name, "false").lower() not in ("true", "false"):
        raise ValueError(f"{_name} must be true or false")
