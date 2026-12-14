# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check and prepare single-item write requests before they are sent."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
import time
from typing import ClassVar, Optional
from uuid import UUID

from azure.core.utils import CaseInsensitiveDict

from .._base import _get_match_headers, _validate_resource
from ._item_request import binding_partition_key, check_conditions, item_settings, normalized_key
from ._write_body import (
    build_create_document, build_patch_operations_payload, require_item_body, serialize_body_to_bytes,
    serialize_document,
)
from .partition_key_input import BindingPartitionKey
from .request_settings import RequestSettings, reject_trigger_option, reject_unsupported_header


DELETE_ALL = "delete_all_items_by_partition_key"
_DELETES = ("delete_item", DELETE_ALL)


@dataclass(frozen=True)
class PreparedWrite:
    protocol_version: ClassVar[int] = 4
    op: str
    container_link: str
    item_id: Optional[str]
    item_self_link: Optional[str]
    partition_key: BindingPartitionKey
    body_bytes: bytes
    settings: RequestSettings
    headers: dict[str, str]
    patch_strategy: Optional[str] = None
    patch_tracking_id: Optional[str] = None


_EXTRACT = object()
_UNSUPPORTED = frozenset({
    "availability_strategy", "availabilityStrategy", "read_consistency_strategy", "retry_write",
    "populate_query_metrics", "populateQueryMetrics", "connection_timeout", "read_timeout",
    "consistency_level", "consistencyLevel", "raw_request_hook", "raw_response_hook", "transport",
    "proxy_config", "proxies", "ssl_config", "connection_verify", "connection_cert", "retry_throttle_backoff_max",
    "network_span_namer", "user_agent", "user_agent_overwrite", "user_agent_use_env", "threshold_steps_ms",
})


def validate_write_options(op, kwargs):
    """Check feed_options even when request_options is given.

    This way an unsupported option or a conflicting condition is not missed.

    :param str op: The name of the write operation, such as ``create_item``.
    :param dict kwargs: The keyword arguments passed to the write operation.
    """
    conditions = []

    def collect_headers(headers):
        if not isinstance(headers, Mapping):
            raise TypeError("initial_headers must be a mapping.")
        for key, value in headers.items():
            if not isinstance(key, str):
                raise TypeError("Request header names must be strings.")
            reject_unsupported_header(key, supports_read_consistency=False)
            if key.lower() in ("if-match", "if-none-match") and value is not None:
                conditions.append((key.lower(), value))

    def collect_condition(condition, source):
        if condition is not None:
            if op == "create_item":
                raise TypeError(f"create_item() does not support ETag conditions from {source!r}.")
            if not isinstance(condition, Mapping):
                raise TypeError("accessCondition must be a dictionary.")
            kind = condition.get("type")
            if kind not in ("IfMatch", "IfNoneMatch"):
                raise ValueError("accessCondition requires type IfMatch or IfNoneMatch.")
            conditions.append(("if-match" if kind == "IfMatch" else "if-none-match", condition.get("condition")))

    for opts in (kwargs, kwargs.get("request_options"), kwargs.get("feed_options")):
        if opts is None:
            continue
        if not isinstance(opts, Mapping):
            raise TypeError(f"{op}() options must be a mapping.")
        for key in opts:
            if op == "create_item" and key == "enable_automatic_id_generation":
                raise TypeError("create_item() no longer accepts enable_automatic_id_generation; "
                                "supply a non-empty 'id' in the item body.")
            reject_trigger_option(key)
            if key in _UNSUPPORTED or (
                op in _DELETES and key in ("no_response", "responsePayloadOnWriteDisabled")
            ) or (
                op == "execute_item_batch" and key in ("max_item_count", "maxItemCount")
            ):
                public = {
                    "availabilityStrategy": "availability_strategy",
                    "populateQueryMetrics": "populate_query_metrics",
                    "responsePayloadOnWriteDisabled": "no_response",
                }.get(key, key)
                raise TypeError(f"{op}() does not support option {public!r}.")
        for name in ("initial_headers", "initialHeaders"):
            if opts.get(name) is not None:
                collect_headers(opts[name])
        if opts is not kwargs:
            collect_headers(opts)
            collect_condition(opts.get("accessCondition"), "accessCondition")
    collect_condition(kwargs.pop("access_condition", None), "access_condition")
    for key in ("if_match", "if_none_match"):
        value = kwargs.pop(key, None)
        if value is not None:
            if op == "create_item":
                raise TypeError(f"create_item() does not support {key!r}.")
            conditions.append((key.replace("_", "-"), value))
    if op == "create_item":
        for key in ("etag", "match_condition"):
            if kwargs.get(key) is not None:
                raise TypeError(f"create_item() does not support {key!r}.")
    if kwargs.get("etag") is not None and not isinstance(kwargs["etag"], str):
        raise TypeError("etag must be a string.")
    match, no_match = _get_match_headers(kwargs)
    kwargs.pop("etag", None)
    conditions.extend((k, v) for k, v in (("if-match", match), ("if-none-match", no_match)) if v is not None)
    condition = check_conditions(op, conditions)
    if condition is not None:
        kwargs["if_match"] = condition


def resolve_no_response(kwargs, options, connection):
    setting = kwargs.pop("no_response", None)
    nested = options.pop("responsePayloadOnWriteDisabled", None)
    if setting is not None:
        return setting
    return nested if nested is not None else connection.connection_policy.ResponsePayloadOnWriteDisabled


def _patch_options(kwargs, options):
    """Take the patch-only options out of the call and check them.

    :param dict kwargs: The call's keyword arguments. The patch options are removed.
    :param dict options: The call's request options. ``filterPredicate`` is removed.
    :return: The patch operations, filter predicate, patch strategy, and tracking ID.
    :rtype: tuple
    """
    operations = kwargs.pop("patch_operations")
    tracking_id = kwargs.pop("patch_tracking_id", None)
    if tracking_id is not None:
        if not isinstance(tracking_id, (str, UUID)):
            raise TypeError("patch_tracking_id must be a UUID or a UUID string.")
        try:
            tracking_id = str(UUID(tracking_id) if isinstance(tracking_id, str) else tracking_id)
        except ValueError as exc:
            raise ValueError("patch_tracking_id must be a valid UUID.") from exc
    strategy = kwargs.pop("patch_strategy", None)
    if strategy is not None and not isinstance(strategy, str):
        raise TypeError("patch_strategy must be a string.")
    if strategy not in (None, "Auto", "ServerSide", "ClientSide"):
        raise ValueError("patch_strategy must be 'Auto', 'ServerSide', or 'ClientSide'.")
    predicate = kwargs.pop("filter_predicate")
    nested_predicate = options.pop("filterPredicate", None)
    if predicate is None:
        predicate = nested_predicate
    if strategy == "ClientSide" and predicate is not None:
        raise ValueError("ClientSide patch_strategy does not support filter_predicate.")
    return operations, predicate, strategy, tracking_id


def take_request_options(kwargs, default_timeout):
    """Copy the call's request options into kwargs and fill in the client's default timeout.

    :param dict kwargs: The call's keyword arguments. Updated in place.
    :param default_timeout: The client's timeout in seconds, or None for no timeout.
    :type default_timeout: float or int or None
    :return: The copied request options.
    :rtype: dict
    """
    options = dict(kwargs.pop("request_options", kwargs.pop("feed_options", None)) or {})
    kwargs["request_options"] = options
    if kwargs.get("timeout", options.get("timeout")) is None and default_timeout is not None:
        kwargs["timeout"] = default_timeout
    return options


def prepare_write(container, op, kwargs, default_timeout, client_headers=None):  # pylint: disable=too-many-locals,too-many-statements
    started = time.monotonic()
    connection = container.client_connection
    validate_write_options(op, kwargs)
    options = take_request_options(kwargs, default_timeout)
    if op == "create_item" and "accessCondition" in options:
        raise TypeError("create_item() does not support request option 'accessCondition'.")
    body = kwargs.pop("body") if op in ("create_item", "upsert_item", "replace_item") else None
    target = kwargs.pop("item") if op in ("replace_item", "patch_item", "delete_item") else None
    item_id = target if isinstance(target, str) else None
    link = None
    if op in ("replace_item", "patch_item", "delete_item") and item_id is None:
        link = target["_self"]
        if not isinstance(link, str):
            raise TypeError(f"{op} target _self must be a string.")
    pk = kwargs.pop("partition_key") if op in ("patch_item", *_DELETES) else options.pop("partitionKey", _EXTRACT)
    pk = normalized_key(pk)
    key = BindingPartitionKey("extract") if pk is _EXTRACT else binding_partition_key(pk)
    indexing = None
    if op == "create_item":
        indexing = kwargs.pop("indexing_directive")
        nested_indexing = options.pop("indexingDirective", None)
        if indexing is None:
            indexing = nested_indexing
    no_response = None if op in _DELETES else resolve_no_response(kwargs, options, connection)
    strategy = None
    tracking_id = None
    if op == "patch_item":
        operations, predicate, strategy, tracking_id = _patch_options(kwargs, options)
    headers, settings, deadline = item_settings(
        kwargs, CaseInsensitiveDict(connection.default_headers), operation=op, started=started,
        client_headers=client_headers,
    )
    if indexing is not None:
        # The option wins over a raw header. 0 (Default) sends no header, as in earlier versions.
        headers.pop("x-ms-indexing-directive", None)
    cached = connection._container_properties_cache.get(  # pylint: disable=protected-access
        container.container_link, {}
    )
    settings = replace(
        settings, no_response=no_response,
        resource=replace(settings.resource, container_rid=cached.get("_rid")),
        item=replace(settings.item, indexing_directive=indexing or None),
    )
    compact = connection._enable_compact_utf8_item_writes  # pylint: disable=protected-access
    body_bytes = b""
    if op == "patch_item":
        payload = build_patch_operations_payload(operations, filter_predicate=predicate)
        body_bytes = serialize_body_to_bytes(payload, ensure_ascii=not compact, allow_nan=False)
    elif op not in _DELETES:
        require_item_body(body, op)
        if op == "create_item":
            body = build_create_document(body)
        elif isinstance(body, Mapping):
            body = dict(body)
            _validate_resource(body)
            if op == "upsert_item" and body.get("id", "") == "":
                raise ValueError("upsert_item requires a non-empty 'id' in the item body.")
        document = serialize_document(body, operation=op, compact_utf8=compact)
        body_bytes = document.body_bytes
        if op != "replace_item":
            item_id = document.body_id
    prepared = PreparedWrite(op, container.container_link, item_id, link, key, body_bytes, settings, headers,
                             patch_strategy=strategy, patch_tracking_id=tracking_id)
    return prepared, deadline
