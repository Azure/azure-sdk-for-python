# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Prepare and send database, container, and offer requests."""
from __future__ import annotations

import asyncio  # pylint: disable=do-not-import-asyncio
from collections.abc import Mapping
from contextlib import asynccontextmanager, contextmanager
from copy import deepcopy
from dataclasses import dataclass
import json
from threading import TIMEOUT_MAX
import time
from typing import ClassVar, Optional

from .._base import build_options, _validate_resource
from .._constants import _Constants
from .._cosmos_responses import CosmosDict
from .._diagnostic_logging import record_excluded_locations, record_timeout
from .._helpers._arguments import validate_locations
from ..exceptions import CosmosClientTimeoutError
from ..http_constants import HttpHeaders
from ._item_request import operation_timeout
from .item_client import OperationContext, _remaining, _Response
from .request_settings import (
    HedgingSettings, ItemSettings, QuerySettings, RequestSettings, ResourceSettings, reject_unsupported_header,
)

_RESOURCE_WRITES = {
    "create_database", "delete_database", "create_container", "replace_container", "delete_container",
    "replace_throughput",
}


@dataclass(frozen=True)
class PreparedResource:
    protocol_version: ClassVar[int] = 4
    op: str
    container_link: str
    target_id: Optional[str]
    body_bytes: bytes
    headers: dict
    settings: RequestSettings


def budget(connection, kwargs, options=None):
    if options is None:
        options = kwargs.get("request_options", kwargs.get("feed_options")) or {}
    timeout = kwargs.get("timeout", options.get("timeout"))
    if timeout is None:
        timeout = connection.item_client._default_timeout  # pylint: disable=protected-access
    timeout = operation_timeout(timeout)
    record_timeout(timeout)
    deadline = kwargs.get("_resource_deadline")
    if deadline is None and timeout is not None:
        started_at = kwargs.get("_resource_started_at")
        deadline = (time.monotonic() if started_at is None else started_at) + timeout
    return timeout, deadline


def nested_options(connection, kwargs):
    """Build options for internal calls that share the public call's deadline.

    :param connection: The connection that supplies the default timeout.
    :type connection: CosmosClientConnection or CosmosClientConnectionAsync
    :param dict kwargs: Options from the public call.
    :return: Options for the internal request.
    :rtype: dict
    """
    timeout, deadline = budget(connection, kwargs)
    opts = kwargs.get("request_options", kwargs.get("feed_options")) or {}
    nested = {"timeout": timeout, "_resource_deadline": deadline}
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


def resource_options(kwargs, *, feed_operation=None):
    retired = {"session_token", "sessionToken", "populate_query_metrics", "populateQueryMetrics",
               "no_response", "responsePayloadOnWriteDisabled", "retry_write", "read_timeout",
               "enable_cross_partition_query", "enableCrossPartitionQuery"}
    for source in (kwargs, kwargs.get("request_options") or {}, kwargs.get("feed_options") or {}):
        if feed_operation:
            if "availability_strategy" in source or "availabilityStrategy" in source:
                raise TypeError(f"{feed_operation} does not support availability_strategy.")
            if "content_type" in source or "contentType" in source:
                raise TypeError(f"{feed_operation} does not support content_type.")
        forbidden = retired.intersection(source)
        if forbidden:
            raise TypeError(f"Management operations do not support {sorted(forbidden)[0]!r}.")
    for key in ("request_options", "feed_options"):
        if key in kwargs:
            if kwargs[key] is not None and not isinstance(kwargs[key], Mapping):
                raise TypeError(f"{key} must be a mapping.")
            kwargs[key] = deepcopy(dict(kwargs[key] or {}))
    extras = {key: kwargs.pop(key) for key in ("read_consistency_strategy", "utf8_decoding_mode") if key in kwargs}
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
                  "read_consistency_strategy": "read_consistency_strategy", "utf8_decoding_mode": "utf8_decoding_mode"}


def _reject_header(op, name):
    if op in ("replace_container", "delete_container") and name.lower() == HttpHeaders.IntendedCollectionRID:
        raise TypeError(
            f"{HttpHeaders.IntendedCollectionRID} is not supported. To avoid replacing or deleting a recreated "
            "container, pass the original container's etag with match_condition=MatchConditions.IfNotModified."
        )
    reject_unsupported_header(name, supports_read_consistency=False)


def _request_headers(op, options):
    headers = {}
    initial = options.pop("initialHeaders", None)
    if initial is not None and not isinstance(initial, Mapping):
        raise TypeError("initial_headers must be a mapping.")
    for name, value in (initial or {}).items():
        if not isinstance(name, str):
            raise TypeError("Request header names must be strings.")
        _reject_header(op, name)
        if value is not None:
            headers[name.lower()] = str(value)
    for name in tuple(options):
        if name.lower().startswith("x-ms-") or name.lower() in ("if-match", "if-none-match", "prefer"):
            _reject_header(op, name)
            headers[name.lower()] = str(options.pop(name))
    for name in ("timeout", _Constants.OperationStartTime):
        options.pop(name, None)
    return headers


def _resource_fields(op, options, headers):
    allowed = {"contentType"}
    if op in ("create_database", "create_container"):
        manual = options.get("offerThroughput") is not None or HttpHeaders.OfferThroughput in headers
        autoscale = options.get("autoUpgradePolicy") is not None or HttpHeaders.AutoscaleSettings in headers
        if manual and autoscale:
            raise ValueError("Specify manual throughput or autoscale, not both.")
        allowed.update(("offerThroughput", "autoUpgradePolicy", "offerType", "offerEnableRUPerMinuteThroughput",
                        "disableRUPerMinuteUsage"))
    if op == "read_container":
        allowed.update(("populatePartitionKeyRangeStatistics", "populateQuotaInfo"))
    if op in ("get_throughput", "replace_throughput", "read_offer"):
        allowed.add("containerRID")
    resource = {_RESOURCE_FIELDS[k]: options.pop(k) for k in allowed if k in options}
    if isinstance(resource.get("offer_throughput"), int):
        if not -(2**63) <= resource["offer_throughput"] < 2**63:
            raise ValueError("offer_throughput must fit a signed 64-bit integer.")
    return resource


def _query_fields(op, options, headers, default_headers):
    query = {field: options.pop(k) for k, field in _QUERY_FIELDS.items() if k in options}
    if query and not op.startswith(("list_", "query_")):
        raise TypeError(f"{op} does not support feed paging options.")
    size = query.get("max_item_count")
    if op.startswith(("list_", "query_")):
        raw_count = headers.pop("x-ms-max-item-count", default_headers.get("x-ms-max-item-count"))
        if size is None and raw_count is not None:
            size = query["max_item_count"] = int(raw_count)
    if size is not None:
        if type(size) is not int:  # pylint: disable=unidiomatic-typecheck
            raise TypeError("max_item_count must be an integer.")
        if size == 0 or not -1 <= size < 2**31:
            raise ValueError("max_item_count must be -1 or a positive signed 32-bit integer.")
    return query


def _common_fields(options, headers, default_headers):
    common = {field: options.pop(k) for k, field in _COMMON_FIELDS.items() if k in options}
    for field, header in (
        ("priority", "x-ms-cosmos-priority-level"),
        ("throughput_bucket", "x-ms-cosmos-throughput-bucket"),
    ):
        if common.get(field) is not None:
            headers.pop(header, None)
        elif header not in headers:
            common[field] = default_headers.get(header)
    if common.get("priority") is not None:
        if not isinstance(common["priority"], str):
            raise TypeError("priority must be High or Low.")
        common["priority"] = common["priority"].capitalize()
    if common.get("excluded_locations") is not None:
        validate_locations(common["excluded_locations"], "excluded_locations")
        common["excluded_locations"] = tuple(common["excluded_locations"])
    return common


def _settings(op, options, headers, default_headers, timeout, hedging):
    resource = _resource_fields(op, options, headers)
    query = _query_fields(op, options, headers, default_headers)
    common = _common_fields(options, headers, default_headers)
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
    return RequestSettings(timeout_seconds=timeout, hedging=hedging, item=ItemSettings(**item),
                           resource=ResourceSettings(**resource), query=QuerySettings(**query), **common)


def prepare(connection, op, link, body, options, kwargs):
    timeout, deadline = budget(connection, kwargs, options)
    unknown = kwargs.keys() - {
        "timeout", "tracing_attributes", "tracing_options", "_resource_deadline", "_resource_started_at",
        _Constants.OperationStartTime, "_resource_metrics",
    }
    if unknown:
        raise TypeError(f"{op} does not support option {sorted(unknown)[0]!r}.")
    options = dict(options)
    if "read_consistency_strategy" in options and not op.startswith(("list_", "query_", "read_")):
        raise TypeError(f"{op} does not accept a per-call read_consistency_strategy.")
    hedging = HedgingSettings.from_strategy(options.pop("availabilityStrategy", None))
    headers = _request_headers(op, options)
    settings = _settings(op, options, headers, connection.default_headers, timeout, hedging)
    if settings.excluded_locations is not None:
        record_excluded_locations(settings.excluded_locations)
    if body is not None and op in ("create_database", "create_container", "replace_container"):
        _validate_resource(body, resource_type="database" if op == "create_database" else "container")
    if op in ("read_database", "delete_database", "create_container", "list_containers", "query_containers"):
        parts = link.split("/")
        if len(parts) != 2 or parts[0] != "dbs" or not parts[1]:
            raise ValueError("A database link must be 'dbs/<database-id>'.")
    if op in ("read_container", "replace_container", "delete_container"):
        parts = link.split("/")
        if len(parts) != 4 or parts[::2] != ["dbs", "colls"] or not all(parts):
            raise ValueError("A container link must be 'dbs/<database-id>/colls/<container-id>'.")
    target_id = None
    if op in ("read_database", "delete_database", "read_offer", "replace_throughput"):
        target = body["_self"] if op == "replace_throughput" and body is not None else link
        target_id = target.rstrip("/").rsplit("/", 1)[-1] if target else None
    payload = (body if isinstance(body, bytes) else
               json.dumps(body, separators=(",", ":"), allow_nan=False).encode() if body is not None else b"")
    prepared = PreparedResource(op, link, target_id, payload, headers, settings)
    return prepared, deadline, ResourceContext(connection, op, kwargs.get("_resource_metrics"))


class ResourceContext(OperationContext):
    """Keep each database or container response's headers as the client's last response headers."""

    def __init__(self, connection, operation, metrics=None):
        super().__init__(operation)
        self.connection = connection
        self.metrics = metrics

    def record(self, response):
        if self.metrics is not None:
            self.metrics.record(response)
        self.connection.last_response_headers = response.headers.copy()


def finish(raw, prepared, deadline, context):
    response = _Response(raw)
    context.record(response)
    headers = response.headers
    conditional = response.status_code == 304 and prepared.op in ("read_container", "read_database")
    if not 200 <= response.status_code < 300 and not conditional:
        raise response.error()
    # A confirmed write must not become a timeout while Python handles the reply.
    if prepared.op not in _RESOURCE_WRITES:
        _remaining(deadline)
    if prepared.op in ("replace_throughput", "read_offer") and (
        response.status_code == 202 or headers.get("x-ms-offer-replace-pending", "").lower() == "true"
    ):
        return None
    return CosmosDict(response.json() if response.body() else {}, response_headers=headers)


def request(connection, op, link, body, options, kwargs):
    prepared, deadline, context = prepare(connection, op, link, body, options, kwargs)
    raw = connection.item_client._send_raw(connection, prepared, deadline, context)  # pylint: disable=protected-access
    return finish(raw, prepared, deadline, context)


async def request_async(connection, op, link, body, options, kwargs):
    prepared, deadline, context = prepare(connection, op, link, body, options, kwargs)
    # The binding enforces one deadline across all offer pages. Cancelling it here can lose
    # the charges for completed pages. finish() still checks the deadline on a successful read.
    raw = await connection.item_client._send_raw_async(  # pylint: disable=protected-access
        connection, prepared, deadline, context,
        enforce_timeout=prepared.op not in _RESOURCE_WRITES and prepared.op != "get_throughput")
    return finish(raw, prepared, deadline, context)
