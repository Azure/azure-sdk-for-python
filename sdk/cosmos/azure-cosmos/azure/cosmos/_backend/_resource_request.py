# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Prepare and dispatch database, container and offer requests on the shared driver handle."""
from __future__ import annotations

import asyncio
from collections.abc import Mapping
from contextlib import asynccontextmanager, contextmanager
from copy import deepcopy
from dataclasses import dataclass
import inspect
import json
from threading import TIMEOUT_MAX
import time
from typing import ClassVar, Optional

from .._base import build_options, _validate_resource
from .._constants import _Constants
from .._cosmos_responses import CosmosDict
from ..exceptions import CosmosClientTimeoutError
from ._item_request import _hedging
from ._item_telemetry import ItemTelemetry
from .item_client import _remaining, _Response
from .request_settings import ItemSettings, QuerySettings, RequestSettings, ResourceSettings, reject_unsupported_header


@dataclass(frozen=True)
class PreparedResource:
    protocol_version: ClassVar[int] = 4
    op: str
    container_link: str
    item_id: Optional[str]
    body_bytes: bytes
    headers: dict
    settings: RequestSettings


def validate_hook(hook):
    if hook is not None and (not callable(hook) or any(
        inspect.iscoroutinefunction(f) or inspect.isasyncgenfunction(f)
        for f in (hook, getattr(hook, "__call__", None))
    )):
        raise TypeError("response_hook must be a synchronous callable.")


def notify(hook, *args):
    if hook is not None:
        result = hook(*args)
        if inspect.iscoroutine(result):
            result.close()
        if inspect.isawaitable(result) or inspect.isasyncgen(result):
            raise TypeError("response_hook must be synchronous.")


def budget(connection, kwargs, options=None, *, started_at=None):
    if options is None:
        options = kwargs.get("request_options", kwargs.get("feed_options")) or {}
    timeout = kwargs.get("timeout", options.get("timeout"))
    if timeout is None:
        timeout = connection.item_client._default_timeout
    if timeout is not None:
        if isinstance(timeout, bool) or not isinstance(timeout, (float, int)):
            raise TypeError("timeout must be a number of seconds.")
        if not 1 <= timeout < 2**64:
            raise ValueError("timeout must be finite, >= 1 and < 2**64 seconds.")
    deadline = kwargs.get("_resource_deadline")
    if deadline is None and timeout is not None:
        deadline = (time.monotonic() if started_at is None else started_at) + timeout
    return timeout, deadline


def nested_options(connection, kwargs):
    """Keep the original timeout in settings and pass the shared deadline to every leg."""
    timeout, deadline = budget(connection, kwargs)
    opts = kwargs.get("request_options", kwargs.get("feed_options")) or {}
    nested = {"timeout": timeout, "_resource_deadline": deadline, "_resource_quiet": True}
    for public, internal in (("initial_headers", "initialHeaders"), ("excluded_locations", "excludedLocations"),
                             ("priority", "priorityLevel"), ("throughput_bucket", "throughputBucket")):
        value = kwargs.get(public, opts.get(internal))
        if value is not None:
            nested[public] = deepcopy(value)
    return nested


@contextmanager
def locked(lock, deadline):
    remaining = _remaining(deadline)
    acquired = lock.acquire() if remaining is None else lock.acquire(timeout=min(TIMEOUT_MAX, remaining))
    if not acquired:
        raise CosmosClientTimeoutError()
    try:
        _remaining(deadline)
        yield
    finally:
        lock.release()


@asynccontextmanager
async def locked_async(lock, deadline):
    remaining = _remaining(deadline)
    try:
        if remaining is None:
            await lock.acquire()
        else:
            await asyncio.wait_for(lock.acquire(), remaining)
    except asyncio.TimeoutError as exc:
        raise CosmosClientTimeoutError() from exc
    try:
        _remaining(deadline)
        yield
    finally:
        lock.release()


def resource_options(kwargs):
    retired = {"session_token", "sessionToken", "populate_query_metrics", "populateQueryMetrics",
               "no_response", "responsePayloadOnWriteDisabled", "retry_write", "read_timeout",
               "enable_cross_partition_query", "enableCrossPartitionQuery"}
    for source in (kwargs, kwargs.get("request_options") or {}, kwargs.get("feed_options") or {}):
        forbidden = retired.intersection(source)
        if forbidden:
            raise TypeError(f"Management operations do not support {sorted(forbidden)[0]!r}.")
    for key in ("request_options", "feed_options"):
        if key in kwargs:
            if kwargs[key] is not None and not isinstance(kwargs[key], Mapping):
                raise TypeError(f"{key} must be a mapping.")
            kwargs[key] = deepcopy(dict(kwargs[key] or {}))
    extras = {key: kwargs.pop(key) for key in ("read_consistency_strategy",) if key in kwargs}
    return {**build_options(kwargs), **extras}


_RESOURCE_FIELDS = {
    "containerRID": "container_rid", "offerThroughput": "offer_throughput", "autoUpgradePolicy": "autoscale_settings",
    "offerType": "offer_type", "offerEnableRUPerMinuteThroughput": "enable_ru_per_minute",
    "disableRUPerMinuteUsage": "disable_ru_per_minute",
    "populatePartitionKeyRangeStatistics": "populate_partition_statistics",
    "populateQuotaInfo": "populate_quota_info", "contentType": "content_type",
}
_QUERY_FIELDS = {"maxItemCount": "max_item_count", "continuation": "continuation"}
_COMMON_FIELDS = {"priorityLevel": "priority", "throughputBucket": "throughput_bucket",
                  "excludedLocations": "excluded_locations", "correlatedActivityId": "correlated_activity_id",
                  "read_consistency_strategy": "read_consistency_strategy"}


def prepare(connection, op, link, body, options, kwargs, *, started_at=None):
    validate_hook(kwargs.get("response_hook"))
    timeout, deadline = budget(connection, kwargs, options, started_at=started_at)
    unknown = kwargs.keys() - {
        "timeout", "response_hook", "logger", "logging_enable", "tracing_attributes", "tracing_options",
        "_resource_deadline", "_resource_quiet", "_resource_log", _Constants.OperationStartTime, "timeout_scope",
    }
    if unknown:
        raise TypeError(f"{op} does not support option {sorted(unknown)[0]!r}.")
    options = dict(options)
    read = op.startswith(("list_", "query_", "read_"))
    if "read_consistency_strategy" in options and not read:
        raise TypeError(f"{op} does not accept a per-call read_consistency_strategy.")
    if "availabilityStrategy" in options and op.startswith(("list_", "query_")):
        raise TypeError(f"{op} does not support availability_strategy.")
    hedging = _hedging(options.pop("availabilityStrategy", None))
    headers = {}
    initial = options.pop("initialHeaders", None)
    if initial is not None and not isinstance(initial, Mapping):
        raise TypeError("initial_headers must be a mapping.")
    for name, value in (initial or {}).items():
        if not isinstance(name, str):
            raise TypeError("Request header names must be strings.")
        reject_unsupported_header(name, supports_read_consistency=False)
        if value is not None:
            headers[name.lower()] = str(value)
    for name in tuple(options):
        if name.lower().startswith("x-ms-") or name.lower() in ("if-match", "if-none-match", "prefer"):
            reject_unsupported_header(name, supports_read_consistency=False)
            headers[name.lower()] = str(options.pop(name))
    for name in ("timeout", "timeoutScope", _Constants.OperationStartTime):
        options.pop(name, None)
    allowed = {"contentType"}
    if op in ("create_database", "create_container"):
        allowed.update(("offerThroughput", "autoUpgradePolicy", "offerType", "offerEnableRUPerMinuteThroughput",
                        "disableRUPerMinuteUsage"))
    if op == "read_container":
        allowed.update(("populatePartitionKeyRangeStatistics", "populateQuotaInfo"))
    if op in ("get_throughput", "replace_throughput"):
        allowed.add("containerRID")
    resource = {_RESOURCE_FIELDS[k]: options.pop(k) for k in allowed if k in options}
    if resource.get("offer_throughput") is not None and type(resource["offer_throughput"]) is int:
        if not -(2**63) <= resource["offer_throughput"] < 2**63:
            raise ValueError("offer_throughput must fit a signed 64-bit integer.")
    query = {field: options.pop(k) for k, field in _QUERY_FIELDS.items() if k in options}
    if query and not op.startswith(("list_", "query_")):
        raise TypeError(f"{op} does not support feed paging options.")
    size = query.get("max_item_count")
    if read and op.startswith(("list_", "query_")):
        raw_count = headers.pop("x-ms-max-item-count", connection.default_headers.get("x-ms-max-item-count"))
        if size is None and raw_count is not None:
            size = query["max_item_count"] = int(raw_count)
    if size is not None:
        if type(size) is not int:
            raise TypeError("max_item_count must be an integer.")
        if size == 0 or not -1 <= size < 2**31:
            raise ValueError("max_item_count must be -1 or a positive signed 32-bit integer.")
    common = {field: options.pop(k) for k, field in _COMMON_FIELDS.items() if k in options}
    for field, header in (
        ("priority", "x-ms-cosmos-priority-level"),
        ("throughput_bucket", "x-ms-cosmos-throughput-bucket"),
    ):
        if not common.get(field) and header not in headers and op not in ("get_throughput", "replace_throughput"):
            common[field] = connection.default_headers.get(header)
        elif common.get(field):
            headers.pop(header, None)
    if common.get("priority") is not None:
        if not isinstance(common["priority"], str):
            raise TypeError("priority must be High or Low.")
        common["priority"] = common["priority"].capitalize()
    if common.get("excluded_locations") is not None:
        if isinstance(common["excluded_locations"], str):
            raise TypeError("excluded_locations must be a sequence of regions.")
        common["excluded_locations"] = tuple(common["excluded_locations"])
    condition = options.pop("accessCondition", None)
    item = {}
    if condition:
        name = {"IfMatch": "if_match", "IfNoneMatch": "if_none_match"}.get(condition["type"])
        if not name:
            raise ValueError("Invalid accessCondition type.")
        item[name] = condition["condition"]
        headers.pop(name.replace("_", "-"), None)
    if options:
        raise TypeError(f"{op} does not support request option {next(iter(options))!r}.")
    settings = RequestSettings(timeout_seconds=timeout, hedging=hedging, item=ItemSettings(**item),
                               resource=ResourceSettings(**resource), query=QuerySettings(**query), **common)
    if body is not None and op in ("create_database", "create_container", "replace_container"):
        _validate_resource(body)
    if op in ("read_database", "delete_database", "create_container", "list_containers", "query_containers"):
        parts = link.split("/")
        if len(parts) != 2 or parts[0] != "dbs" or not parts[1]:
            raise ValueError("A database link must be 'dbs/<database-id>'.")
    if op in ("read_container", "replace_container", "delete_container"):
        parts = link.split("/")
        if len(parts) != 4 or parts[::2] != ["dbs", "colls"] or not all(parts):
            raise ValueError("A container link must be 'dbs/<database-id>/colls/<container-id>'.")
    target = body["_self"] if op == "replace_throughput" and body is not None else link
    item_id = target.rstrip("/").rsplit("/", 1)[-1] if target else None
    payload = (body if isinstance(body, bytes) else
               json.dumps(body, separators=(",", ":"), allow_nan=False).encode() if body is not None else b"")
    prepared = PreparedResource(op, link, item_id, payload, headers, settings)
    telemetry = ResourceTelemetry(connection, kwargs, link, op)
    return prepared, deadline, telemetry


class ResourceTelemetry(ItemTelemetry):
    def __init__(self, connection, kwargs, link, operation):
        super().__init__(connection.item_client._telemetry, kwargs, link, operation)
        self.connection = connection
        self.quiet = kwargs.get("_resource_quiet")
        self.logical_log = kwargs.get("_resource_log")

    def log(self, response):
        self.connection.last_response_headers = response.headers.copy()
        if not self.quiet:
            if self.logical_log is None:
                super().log(response)
            else:
                self.logical_log.capture(response)


class ResourceLog:
    """Log the terminal service response, not each leg of a compound public call."""

    def __init__(self, connection, kwargs, link, operation):
        self.telemetry = ItemTelemetry(connection.item_client._telemetry, kwargs, link, operation)
        self.response = None

    def capture(self, response):
        self.response = response

    def __enter__(self):
        return self

    def __exit__(self, *_):
        if self.response is not None:
            self.telemetry.log(self.response)


def finish(raw, prepared, deadline, telemetry, hook):
    response = _Response(telemetry.response(raw))
    telemetry.log(response)
    headers = response.headers
    conditional = response.status_code == 304 and prepared.op in ("read_container", "read_database")
    if not 200 <= response.status_code < 300 and not conditional:
        raise response.error(None, prepared.container_link)
    _remaining(deadline)
    data = CosmosDict(json.loads(response.body()) if response.body() else {}, response_headers=headers)
    if hook is not None:
        if prepared.op == "delete_database":
            notify(hook, headers.copy())
        else:
            notify(hook, headers.copy(), None if conditional or prepared.op.startswith("delete_") else deepcopy(data))
    return data


def request(connection, op, link, body, options, kwargs):
    prepared, deadline, telemetry = prepare(connection, op, link, body, options, kwargs)
    raw = connection.item_client._send_raw(connection, prepared, deadline, None, telemetry, link)
    return finish(raw, prepared, deadline, telemetry, kwargs.get("response_hook"))


async def request_async(connection, op, link, body, options, kwargs):
    prepared, deadline, telemetry = prepare(connection, op, link, body, options, kwargs)
    raw = await connection.item_client._send_raw_async(connection, prepared, deadline, None, telemetry, link,
                                                      enforce_timeout=True)
    return finish(raw, prepared, deadline, telemetry, kwargs.get("response_hook"))
