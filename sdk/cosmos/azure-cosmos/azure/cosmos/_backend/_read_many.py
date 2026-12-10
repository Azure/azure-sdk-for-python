# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Prepare a multi-item read and match returned documents to the requested pairs."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass, replace
import inspect
import json
import math
import time
from typing import ClassVar

from azure.core.utils import CaseInsensitiveDict

from .._base import ParsePaths, _validate_resource
from .._cosmos_responses import CosmosList
from ..exceptions import CosmosHttpResponseError
from ..http_constants import HttpHeaders
from ..partition_key import NonePartitionKeyValue, NullPartitionKeyValue, _Empty, _Undefined
from ._item_request import item_settings, normalize_key_component
from .partition_key_input import BindingPartitionKey
from .read_consistency import validate_read_consistency_strategy
from .request_settings import RequestSettings, reject_unsupported_header, reject_trigger_option

_REQUEST_OPTIONS = {
    "timeout", "read_consistency_strategy", "sessionToken", "initialHeaders", "excludedLocations",
    "priorityLevel", "throughputBucket", "availabilityStrategy", "maxItemCount",
    "maxIntegratedCacheStaleness", "utf8DecodingMode",
}
_KEYWORDS = {
    "timeout", "read_consistency_strategy", "session_token", "initial_headers", "excluded_locations",
    "priority", "throughput_bucket", "availability_strategy", "max_item_count",
    "max_integrated_cache_staleness_in_ms", "utf8_decoding_mode", "response_hook", "_item_operation_deadline",
    "request_options", "feed_options", "options", "tracing_options", "tracing_attributes", "logger", "logging_enable",
}


def _validate_options(kwargs):  # pylint: disable=docstring-missing-param
    """Check all the supplied dictionaries before selecting the options for this call."""
    for opts in (kwargs, kwargs.get("request_options"), kwargs.get("feed_options"), kwargs.get("options")):
        if opts is None:
            continue
        if not isinstance(opts, Mapping):
            raise TypeError("read_items options must be a mapping.")
        if "no_response" in opts or "responsePayloadOnWriteDisabled" in opts:
            raise TypeError("read_items() does not support the 'no_response' option.")
        for name, value in opts.items():
            reject_trigger_option(name)
            if name in ("availability_strategy", "availabilityStrategy") and isinstance(value, Mapping):
                if "threshold_steps_ms" in value:
                    raise TypeError("read_items does not support threshold_steps_ms.")
            if name == "read_consistency_strategy":
                validate_read_consistency_strategy(value)
            if name in ("initial_headers", "initialHeaders") and value is not None:
                if not isinstance(value, Mapping):
                    raise TypeError("initial_headers must be a mapping.")
                for header in value:
                    if not isinstance(header, str):
                        raise TypeError("Request header names must be strings.")
                    reject_unsupported_header(header)
            if name not in (_KEYWORDS if opts is kwargs else _REQUEST_OPTIONS):
                raise TypeError(f"read_items() does not support option {name!r}.")
    if "options" in kwargs or ("request_options" in kwargs and "feed_options" in kwargs):
        raise TypeError("read_items accepts one of request_options or feed_options.")


@dataclass(frozen=True)
class ReadManyItem:
    protocol_version: ClassVar[int] = 4
    item_id: str
    partition_key: BindingPartitionKey


@dataclass(frozen=True)
class PreparedReadMany:
    protocol_version: ClassVar[int] = 4
    op: ClassVar[str] = "read_items"
    container_link: str
    read_many_items: tuple[ReadManyItem, ...]
    headers: dict[str, str]
    settings: RequestSettings


def _component(value):
    if (
        value is NonePartitionKeyValue or isinstance(value, (_Undefined, _Empty))
        or isinstance(value, Mapping) and not value
    ):
        return Ellipsis
    if value is None or value is NullPartitionKeyValue:
        return None
    if isinstance(value, (str, bool)):
        return normalize_key_component(value)
    if isinstance(value, (int, float)):
        value = normalize_key_component(value)
        try:
            if math.isfinite(value):
                return value
        except OverflowError:
            pass
        raise ValueError("read_items partition key numbers must be finite.")
    raise TypeError("read_items partition key components must be scalar values or missing-key sentinels.")


def _sequence(value):
    return isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray))


def _selection(items):
    if not _sequence(items):
        raise TypeError("read_items items must be a sequence of (ID, partition key) pairs.")
    selection = []
    for pair in items:
        if not _sequence(pair) or len(pair) != 2:
            raise TypeError("read_items requires (ID, partition key) pairs.")
        name, key = pair
        if not isinstance(name, str):
            raise TypeError("read_items item IDs must be strings.")
        if not name:
            raise ValueError("read_items item IDs must not be empty.")
        _validate_resource({"id": name})
        parts = tuple(_component(part) for part in key) if _sequence(key) else (_component(key),)
        if not parts:
            raise ValueError("read_items requires a full partition key, not an empty component list.")
        selection.append(ReadManyItem(name, BindingPartitionKey("components", parts)))
    return tuple(selection)


def _identity(name, components):
    # Python considers True == 1, but Cosmos distinguishes booleans from numbers.
    return name, tuple(
        (float, float(part)) if type(part) in (float, int) else (type(part), part) for part in components
    )


def _document_key(row, path):
    value = row
    for part in path:
        if not isinstance(value, dict) or part not in value:
            return Ellipsis
        value = value[part]
    return Ellipsis if isinstance(value, dict) else _component(value)


class ReadManyRequest:  # pylint: disable=docstring-missing-param
    """Keep ordered positions and accumulate successful pages for one read_items call."""

    def __init__(self, container, items, kwargs, default_timeout, client_headers=None):
        started = time.monotonic()
        _validate_options(kwargs)
        self.hook = kwargs.pop("response_hook", None)
        selection = _selection(items)
        self.connection = container.client_connection
        options = dict(kwargs.pop("request_options", kwargs.pop("feed_options", None)) or {})
        inherited = kwargs.pop("_item_operation_deadline", None)
        if kwargs.get("timeout", options.get("timeout")) is None:
            kwargs["timeout"] = default_timeout
        count = kwargs.pop("max_item_count", options.pop("maxItemCount", None))
        if count is not None:
            if type(count) is not int:  # pylint: disable=unidiomatic-typecheck
                raise TypeError("read_items max_item_count must be an integer or None.")
            if count == 0 or count < -1:
                raise ValueError("read_items max_item_count must be positive or -1.")
        cache = kwargs.get("max_integrated_cache_staleness_in_ms")
        if cache is None:
            cache = options.get("maxIntegratedCacheStaleness")
        if cache is not None and (isinstance(cache, bool) or not isinstance(cache, int)):
            raise TypeError("read_items cache staleness must be an integer or None.")
        strategy = kwargs.get("availability_strategy")
        if strategy is None:
            strategy = options.get("availabilityStrategy")
        if strategy is True:
            configured = getattr(self.connection, "availability_strategy", None)
            if configured is not None:
                kwargs["availability_strategy"] = {"threshold_ms": configured.threshold_ms}
        kwargs["request_options"] = options
        defaults = CaseInsensitiveDict(self.connection.default_headers)
        headers, settings, self.deadline = item_settings(
            kwargs, self.hook, defaults, operation="read_items", started=started, client_headers=client_headers)
        if inherited is not None:
            self.deadline = inherited if self.deadline is None else min(inherited, self.deadline)
        settings = replace(settings, query=replace(settings.query, max_item_count=count))
        self.prepared = PreparedReadMany(container.container_link, selection, headers, settings)
        self.identities = [_identity(item.item_id, item.partition_key.values) for item in selection]
        self.requested = set(self.identities)
        self.documents = {}
        self.charge = None

    def set_session_token(self, token):
        if token:
            self.prepared = replace(self.prepared, settings=replace(self.prepared.settings, session_token=token))

    def consume(self, response, paths, session):
        self.connection.last_response_headers = response.headers.copy()
        if not 200 <= response.status_code < 300:
            raise response.error(session, self.prepared.container_link)
        envelope = json.loads(response.body())
        rows = envelope.get("Documents") if isinstance(envelope, dict) else None
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            raise ValueError("read_items received an invalid Documents response.")
        if "x-ms-request-charge" in response.headers:
            self.charge = (self.charge or 0) + float(response.headers["x-ms-request-charge"])
            if not math.isfinite(self.charge):
                raise ValueError("The service returned a non-finite request charge.")
        tokens = [ParsePaths([path]) for path in paths]
        for row in rows:
            identity = _identity(row.get("id"), (_document_key(row, path) for path in tokens))
            if identity not in self.requested:
                raise CosmosHttpResponseError(
                    message="read_items received an item outside the requested ID/partition keys.")
            self.documents.setdefault(identity, row)
        if session is not None and response.headers.get(HttpHeaders.SessionToken):
            headers = response.headers.copy()
            headers.setdefault(HttpHeaders.AlternateContentPath, self.prepared.container_link)
            session.update_session(self.connection, rows[0] if rows else {}, headers)

    def finish(self, remaining):
        headers = CaseInsensitiveDict()
        if self.charge is not None:
            headers["x-ms-request-charge"] = str(self.charge)
        result = CosmosList(
            [deepcopy(self.documents[key]) for key in self.identities if key in self.documents],
            response_headers=headers,
        )
        self.connection.last_response_headers = headers.copy()
        remaining(self.deadline)
        if self.identities and self.hook is not None:
            body = CosmosList(deepcopy(list(result)), response_headers=headers.copy())
            returned = self.hook(headers.copy(), body)
            if inspect.iscoroutine(returned):
                returned.close()
            if inspect.isawaitable(returned) or inspect.isasyncgen(returned):
                raise TypeError("read_items response_hook must be synchronous.")
        return result
