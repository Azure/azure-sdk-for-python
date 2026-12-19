# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Owned item preparation and cleanup outside bounded point-operation measurements.

Writes require a manifest from profiling_restore_orders.py --initialize and its
namespace in WORKLOAD_ITEM_NAMESPACE. Retain the manifest for recovery after a
crash; no per-operation ownership journal is written during measurement.

With WORKLOAD_OWNED_INVENTORY=external the workload runs no namespace query.
Run profiling_owned_items.py --check-empty before it and --sweep after it.
"""

from array import array
import asyncio
import gc
import json
import os
from pathlib import Path
import random
import time

from azure.core import MatchConditions
from azure.cosmos.aio import CosmosClient
from azure.cosmos.exceptions import CosmosResourceExistsError, CosmosResourceNotFoundError

from perf_results import OPERATIONS
from profiling_restore_orders import load_manifest, restoration_config, validate_owned_order
import workload_configs as config
import workload_utils as utils

_NO_ACTIVITY = bytes(16)


class NamespaceClaim:
    def __init__(self, namespace):
        # Outside the order prefix so inventory and cleanup never include the claim.
        self.item_id = f"workload-claim-{namespace}"
        self.etag = None

    async def acquire(self, container, extra):
        properties = await container.read(**extra)
        if (properties.get("partitionKey", {}).get("paths") != ["/id"]
                or properties.get("defaultTtl") is not None):
            raise ValueError("Bounded writes require partition key /id and no container TTL")
        try:
            item = await container.create_item({"id": self.item_id}, no_response=False, **extra)
        except CosmosResourceExistsError as exc:
            raise RuntimeError(
                f"Namespace already claimed ({self.item_id}); verify the previous run stopped before recovery"
            ) from exc
        if not item or not item.get("_etag"):
            raise RuntimeError(f"Missing ETag for namespace claim {self.item_id}; explicit recovery required")
        self.etag = item["_etag"]

    async def release(self, container, extra):
        await container.delete_item(
            self.item_id, partition_key=self.item_id, etag=self.etag,
            match_condition=MatchConditions.IfNotModified, **extra,
        )
        self.etag = None


async def _run_maintenance(items, operation):
    concurrency = config.WORKLOAD_MAINTENANCE_CONCURRENCY
    if concurrency == 1:
        for item in items:
            await operation(item)
        return
    pending = iter(items)
    failed = False

    async def worker():
        nonlocal failed
        try:
            while not failed:
                try:
                    item = next(pending)
                except StopIteration:
                    return
                await operation(item)
        except BaseException:
            failed = True
            raise

    workers = [asyncio.create_task(worker()) for _ in range(concurrency)]
    try:
        await asyncio.gather(*workers)
    finally:
        await asyncio.gather(*workers, return_exceptions=True)


class _SentIds:
    """Append-only ID log that full garbage collections do not walk one ID at a time.

    A plain list of every created ID makes each full collection slower as the run goes on,
    which shows up as measured latency. Full chunks become tuples of strings, which CPython
    stops tracking, so a full collection visits one entry per chunk.
    """

    _CHUNK = 1024

    def __init__(self):
        self._sealed = []
        self._open = []

    def append(self, item_id):
        self._open.append(item_id)
        if len(self._open) >= self._CHUNK:
            self._sealed.append(tuple(self._open))
            self._open = []

    def __iter__(self):
        for chunk in self._sealed:
            yield from chunk
        yield from self._open


class PointMeasurement:
    def __init__(self, container, operation):
        if operation not in {"read", "create", "upsert", "replace", "delete", "patch"}:
            raise ValueError("Unsupported bounded point operation")
        self.container = container
        self.operation = operation
        self.label = OPERATIONS[operation]
        self.namespace = config.WORKLOAD_ITEM_NAMESPACE
        self.prefix = f"order-{self.namespace}-"
        self.items = []
        self.existing_ids = set()
        # IDs sent in creating calls, acknowledged or not (a timeout may still have created the item).
        self.sent_ids = _SentIds()
        self.expected_items = 0
        self.delete_index = 0
        self.owns_namespace = False
        self.claim = NamespaceClaim(self.namespace)
        self._op_times = None
        self._timing_header = None
        self._op_detail = None
        self._op_activity = None
        self._detail_counts = None

    def _maintenance_client(self):
        return CosmosClient(
            config.COSMOS_URI, config.COSMOS_CREDENTIAL,
            preferred_locations=config.PREFERRED_LOCATIONS,
            excluded_locations=config.CLIENT_EXCLUDED_LOCATIONS,
        )

    @staticmethod
    def _container(client):
        return client.get_database_client(config.COSMOS_DATABASE).get_container_client(config.COSMOS_CONTAINER)

    def _owned_items(self, container):
        return container.query_items(
            "SELECT * FROM c WHERE STARTSWITH(c.id, @prefix)",
            parameters=[{"name": "@prefix", "value": self.prefix}],
            **utils._extra_kwargs(config.REQUEST_EXCLUDED_LOCATIONS),
        )

    def _new_item(self):
        item = utils.create_random_item()
        if not item["id"].startswith(self.prefix):
            raise ValueError("Generated item does not belong to the measurement namespace")
        return item

    def _existing_item(self):
        item = self._new_item()
        item["id"] = random.choice(self.items)
        item["customerId"] = "customer-" + item["id"].removeprefix("order-")
        return item

    async def prepare(self, stop_event):
        if self.operation == "read":
            return
        selected = restoration_config(os.environ, (
            config.COSMOS_URI, config.COSMOS_DATABASE, config.COSMOS_CONTAINER,
        ))
        manifest = load_manifest(Path(config.WORKLOAD_MEASUREMENT_MANIFEST), selected)
        if manifest["namespace"] != self.namespace:
            raise ValueError("Measurement namespace differs from the saved ownership manifest")
        extra = utils._extra_kwargs(config.REQUEST_EXCLUDED_LOCATIONS)
        async with self._maintenance_client() as client:
            container = self._container(client)
            await self.claim.acquire(container, extra)
            if config.WORKLOAD_OWNED_INVENTORY == "query":
                async for _ in self._owned_items(container):
                    raise ValueError("Measurement namespace is not empty; recover it explicitly before a new run")
            self.owns_namespace = True
            count = (
                config.WORKLOAD_DELETE_ITEM_COUNT if self.operation == "delete"
                else config.MAX_ITEM_INDEX + 1 if self.operation in ("upsert", "replace", "patch")
                else 0
            )
            seal = self.operation == "delete" and config.WORKLOAD_DELETE_POOL_SEAL

            async def create_owned(_):
                if stop_event.is_set():
                    raise RuntimeError("Measurement interrupted during item preparation")
                item = self._new_item()
                item["quantity"] = 2
                await container.create_item(item, **extra)
                self.items.append(item["id"])
                if not seal:
                    self.existing_ids.add(item["id"])
                self.expected_items += 1
            await _run_maintenance(range(count), create_owned)
            if seal:
                # Rebinding drops the only list reference; an all-str tuple becomes
                # untracked by the next collection that examines it.
                self.items = tuple(self.items)

    def build_call(self, operation):
        """Return ``(label, fn, args, kwargs)`` for one fixed-rate call on owned items."""
        if operation != self.operation:
            raise ValueError("Fixed-rate operation differs from the bounded measurement operation")
        extra = utils._extra_kwargs(config.REQUEST_EXCLUDED_LOCATIONS)
        if operation == "read":
            return utils._build_fixed_rate_call(self.container, "read", extra)
        call, args, kwargs, on_success = self._prepare_call(extra)

        async def tracked(*call_args, **call_kwargs):
            result = await call(*call_args, **call_kwargs)
            on_success()
            return result
        return self.label, tracked, args, kwargs

    def _prepare_call(self, extra):
        """Pick the next owned item; return the call and its ownership update on success."""
        creates_item = self.operation == "create"
        if self.operation == "create":
            item = self._new_item()
            self.sent_ids.append(item["id"])
            call, args = self.container.create_item, (item,)
        elif self.operation == "upsert":
            item = utils._get_upsert_item(self._existing_item)
            if not item["id"].startswith(self.prefix):
                raise ValueError("Upsert item does not belong to the measurement namespace")
            call, args = self.container.upsert_item, (item,)
            creates_item = item["id"] not in self.existing_ids
            if creates_item:
                self.sent_ids.append(item["id"])
            extra.update(etag=None, match_condition=None)
        elif self.operation == "replace":
            item = self._existing_item()
            call, args = self.container.replace_item, (item["id"], item)
        elif self.operation == "patch":
            item_id = random.choice(self.items)
            call, args = self.container.patch_item, (item_id, item_id, utils._patch_operations())
        else:
            if self.delete_index >= len(self.items):
                raise RuntimeError("Prepared delete pool exhausted; measurement is incomplete")
            item_id = self.items[self.delete_index]
            self.delete_index += 1
            call, args = self.container.delete_item, (item_id, item_id)

        def on_success():
            if creates_item:
                self.expected_items += 1
            elif self.operation == "delete":
                self.expected_items -= 1
        return call, args, extra, on_success

    def pool_state(self):
        return {
            "pool_type": type(self.items).__name__, "pool_len": len(self.items),
            "pool_tracked": gc.is_tracked(self.items), "existing_ids_len": len(self.existing_ids),
        }

    def begin_op_timing(self):
        """Start recording measured calls when WORKLOAD_OP_TIMING_FILE is set; called before measurement."""
        if not config.WORKLOAD_OP_TIMING_FILE:
            return
        self._timing_header = {"operation": self.operation, "at_measurement_start": self.pool_state()}
        if config.WORKLOAD_POOL_GC_CHECK:
            gc.collect()
            self._timing_header["after_full_collect"] = self.pool_state()
        self._op_times = array("q")
        if config.WORKLOAD_OP_DETAIL:
            # Flat arrays: per-call details add no long-lived objects for the garbage collector to walk.
            self._op_detail = array("q")
            self._op_activity = bytearray()
            self._detail_counts = dict.fromkeys(
                ("no_result_call", "missing_server_ms", "missing_diagnostics", "parse_errors"), 0)
        self._timing_header["window_start_ns"] = time.perf_counter_ns()

    def end_op_timing(self, planned_stop_ns):
        """Write ``start_ns, end_ns, succeeded`` per measured call after a JSON header line.

        With WORKLOAD_OP_DETAIL, also write ``<file>.detail``: a JSON header line, then
        ``server_us, sdk_us, requests`` per call (-1 when absent) in the same call order,
        then 16 activity-ID bytes per call (zeros when absent).
        """
        times, self._op_times = self._op_times, None
        if times is None:
            return
        header = {**self._timing_header, "planned_stop_ns": planned_stop_ns, "calls": len(times) // 3,
                  "at_measurement_end": self.pool_state(), "clock": "time.perf_counter_ns"}
        with open(config.WORKLOAD_OP_TIMING_FILE, "wb") as f:
            f.write(json.dumps(header).encode() + b"\n")
            times.tofile(f)
        detail, self._op_detail = self._op_detail, None
        if detail is None:
            return
        activity, self._op_activity = self._op_activity, None
        detail_header = {
            "calls": len(detail) // 3, "fields": ["server_us", "sdk_us", "requests"],
            "activity_bytes_per_call": 16, "counts": self._detail_counts,
            "server_source": utils._SERVER_DURATION_HEADER,
            "sdk_source": "CosmosDiagnostics.duration_ms",
            "requests_source": "CosmosDiagnostics.request_count",
            "activity_source": "CosmosDiagnostics.activity_id",
        }
        with open(config.WORKLOAD_OP_TIMING_FILE + ".detail", "wb") as f:
            f.write(json.dumps(detail_header).encode() + b"\n")
            detail.tofile(f)
            f.write(activity)

    def _record_detail(self, result):
        """Append one call's server time, SDK-reported duration, request count and activity ID.

        The SDK duration is v5 Python's own time for the whole operation, rounded to 0.01 ms.
        It includes the Rust driver's time; it is not the driver's time alone.
        A failed call has no result, so it records -1 values and is counted as ``no_result_call``.
        """
        detail = self._op_detail
        if detail is None:
            # Call finished after the measurement window closed; its timing row is dropped too.
            return
        counts = self._detail_counts
        server_us = sdk_us = requests = -1
        act = _NO_ACTIVITY
        headers = utils._result_headers(result)
        if headers is None:
            counts["no_result_call"] += 1
        else:
            server_ms = headers.get(utils._SERVER_DURATION_HEADER)
            if server_ms is None:
                counts["missing_server_ms"] += 1
            else:
                try:
                    server_us = round(float(server_ms) * 1000)
                except (TypeError, ValueError):
                    counts["parse_errors"] += 1
            diagnostics = getattr(result, "diagnostics", None)
            if diagnostics is None:
                counts["missing_diagnostics"] += 1
            else:
                try:
                    sdk_us = round(diagnostics.duration_ms * 1000)
                    if diagnostics.request_count is not None:
                        requests = int(diagnostics.request_count)
                    if diagnostics.activity_id:
                        act = bytes.fromhex(diagnostics.activity_id.replace("-", ""))
                        if len(act) != 16:
                            raise ValueError(diagnostics.activity_id)
                except (TypeError, ValueError):
                    counts["parse_errors"] += 1
                    act = _NO_ACTIVITY
        detail.extend((server_us, sdk_us, requests))
        self._op_activity += act

    async def run(self, stats):
        if self.operation == "read":
            await utils.read_item_concurrently(self.container, config.REQUEST_EXCLUDED_LOCATIONS, 1, stats)
            return
        call, args, extra, on_success = self._prepare_call(utils._extra_kwargs(config.REQUEST_EXCLUDED_LOCATIONS))
        times = self._op_times
        start_ns = time.perf_counter_ns() if times is not None else 0
        succeeded, result = await utils._timed_call_async(
            self.label, stats, call, *args, _return_outcome=True, **extra,
        )
        if times is not None:
            times.extend((start_ns, time.perf_counter_ns(), 1 if succeeded else 0))
            if self._op_detail is not None:
                self._record_detail(result)
        if succeeded:
            on_success()
        return succeeded

    async def cleanup(self):
        if self.claim.etag is None:
            return
        extra = utils._extra_kwargs(config.REQUEST_EXCLUDED_LOCATIONS)
        async with self._maintenance_client() as client:
            container = self._container(client)
            try:
                if not self.owns_namespace:
                    return
                if config.WORKLOAD_OWNED_INVENTORY == "external":
                    await self._delete_tracked(container, extra)
                    return
                items = [item async for item in self._owned_items(container)]
                complete_inventory = len(items) >= self.expected_items
                for item in items:
                    validate_owned_order(item, self.namespace)
                # Validate the full inventory before deleting; never touch baseline orders.
                async def delete_owned(item):
                    await container.delete_item(
                        item["id"], partition_key=item["id"], etag=item["_etag"],
                        match_condition=MatchConditions.IfNotModified, **extra,
                    )
                await _run_maintenance(items, delete_owned)
                async for _ in self._owned_items(container):
                    raise RuntimeError("Owned measurement items remain after cleanup")
                if not complete_inventory:
                    raise RuntimeError("Cleanup inventory did not cover all acknowledged items; explicit recovery required")
            finally:
                self.owns_namespace = False
                await self.claim.release(container, extra)

    async def _delete_tracked(self, container, extra):
        """Delete every prepared or sent ID; the external sweep then proves the namespace is empty."""
        ids = list(dict.fromkeys([*self.items, *self.sent_ids]))
        if any(not item_id.startswith(self.prefix) for item_id in ids):
            raise ValueError("Tracked item does not belong to the measurement namespace")
        async def delete_tracked(item_id):
            try:
                await container.delete_item(item_id, partition_key=item_id, **extra)
            except CosmosResourceNotFoundError:
                pass  # already deleted by the measurement, or the create never landed
        await _run_maintenance(ids, delete_tracked)
