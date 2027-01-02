# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Read a container's change feed one page at a time."""
from __future__ import annotations

import base64
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timezone
import json
import math
import warnings

from azure.core.exceptions import DecodeError
from azure.core.utils import CaseInsensitiveDict

from .._backend._item_request import binding_partition_key, item_settings, normalize_key_component
from .._backend._request_validation import max_fan_out
from .._backend.item_client import _remaining
from .._backend.partition_key_input import BindingPartitionKey, UNDEFINED_PARTITION_KEY
from .._backend.request_settings import QuerySettings
from .._cosmos_responses import CosmosItemPaged
from .._diagnostic_logging import PageLogging
from .._routing.routing_range import canonical_epk
from . import _caller_stacklevel
from ._feed_options import take_options, validate_feed_options
from ._feed_paging import _FETCH, FeedPageIterator, FeedPageState
from ._feed_request import _COMMON_KEYWORDS, PreparedFeed, _feed_range, _page_size, _reject_options

OPERATION = "query_items_change_feed"
_CHANGE_FIELDS = frozenset({"current", "previous", "metadata"})
_SETTINGS = ("mode", "start_time", "partition_key", "feed_range", "partition_key_range_id", "is_start_from_beginning")
_OPTIONS = {
    "sessionToken", "initialHeaders", "priorityLevel", "throughputBucket", "excludedLocations", "timeout",
    "session_capturing_disabled",
    "read_consistency_strategy", "utf8DecodingMode",
}
_NOT_A_QUERY = "The change feed does not use a SQL query."
# Options people may expect to work here, with the reason each one is rejected.
_UNSUPPORTED: dict[tuple[str, ...], str] = {
    ("availability_strategy", "availabilityStrategy"): "",
    ("max_integrated_cache_staleness_in_ms", "maxIntegratedCacheStaleness"): "",
    ("disable_ru_per_minute_usage", "disableRUPerMinuteUsage"):
        "The SDK does not support per-request RU-per-minute usage control.",
    ("offer_enable_ru_per_minute_throughput", "offerEnableRUPerMinuteThroughput"):
        "Reading the change feed does not change container throughput.",
    ("no_response", "responsePayloadOnWriteDisabled"): "It applies to write responses, not change-feed reads.",
    ("query_version", "queryVersion"): _NOT_A_QUERY,
    ("supported_query_features", "supportedQueryFeatures"): _NOT_A_QUERY,
    ("is_query_plan_request", "isQueryPlanRequest"): _NOT_A_QUERY,
    ("content_type", "contentType"): "The SDK sets Content-Type itself.",
    ("stream",): "Response bodies are always read in full; paging still works.",
    **{(name,): "The SDK retries reads itself." for name in (
        "retry_total", "retry_connect", "retry_read", "retry_status", "retry_backoff_factor", "retry_backoff_max",
        "retry_on_methods",
    )},
}


def _reject_unsupported(kwargs, supplied):
    for names, reason in _UNSUPPORTED.items():
        if any(name in kwargs or any(name in options for options in supplied) for name in names):
            message = f"{OPERATION}() does not accept {names[0]}; omit this option."
            raise TypeError(f"{message} {reason}" if reason else message)


def _key_components(key):
    """Check a partition key and return it as a list.

    An empty dict in the list stands for a missing value.

    :param object key: The caller's partition key.
    :return: Its components in order.
    :rtype: list
    """
    components = key if isinstance(key, (list, tuple)) else [key]
    if not 1 <= len(components) <= 3 or any(
        isinstance(value, float) and not math.isfinite(value) for value in components
    ):
        raise ValueError("partition_key must contain one to three JSON scalar components.")
    return [{} if value is UNDEFINED_PARTITION_KEY else value for value in map(normalize_key_component, components)]


def _settings(values):
    """Check the change-feed keywords and return them in one standard form.

    The rules are:

    1. ``mode`` is LatestVersion (the default) or AllVersionsAndDeletes.
    2. The start is "Now" (the default), "Beginning" or a datetime, which is stored in UTC.
       ``is_start_from_beginning=True`` means "Beginning" and can't be combined with ``start_time``.
    3. At most one of ``partition_key``, ``feed_range`` and ``partition_key_range_id`` is given.
       ``partition_key=None`` counts: it reads the items whose partition key is null.
    4. AllVersionsAndDeletes starts from "Now" and does not use ``partition_key_range_id``.

    :param dict values: The caller's feed settings.
    :return: Settings for the change feed.
    :rtype: dict
    """
    mode = values.get("mode")
    if mode is None:
        mode = "LatestVersion"
    if not isinstance(mode, str):
        raise TypeError("mode must be a string or None.")
    if mode not in ("LatestVersion", "AllVersionsAndDeletes"):
        raise ValueError("mode must be LatestVersion or AllVersionsAndDeletes.")
    beginning = values.get("is_start_from_beginning")
    if beginning is not None and not isinstance(beginning, bool):
        raise TypeError("is_start_from_beginning must be a bool.")
    if beginning and values.get("start_time") is not None:
        raise ValueError("is_start_from_beginning and start_time are exclusive.")
    start = "Beginning" if beginning else values.get("start_time")
    if start is None:
        start = "Now"
    if isinstance(start, datetime):
        start = start.astimezone(timezone.utc).isoformat()
    elif not isinstance(start, str):
        raise TypeError("start_time must be a datetime, the string 'Now' or 'Beginning', or None.")
    elif start.lower() in ("now", "beginning"):
        start = start.title()
    else:
        raise ValueError("start_time must be Now, Beginning, or a datetime.")
    scopes = [
        key for key in ("partition_key", "feed_range", "partition_key_range_id")
        if key in values and (key == "partition_key" or values[key] is not None)
    ]
    if len(scopes) > 1:
        raise ValueError("partition_key, feed_range and partition_key_range_id are exclusive.")
    if mode == "AllVersionsAndDeletes" and (start != "Now" or "partition_key_range_id" in scopes):
        raise ValueError("AllVersionsAndDeletes must start from 'Now' and cannot use partition_key_range_id.")
    result = {"mode": mode, "start": start, "partition_key": None, "feed_range": None}
    if "partition_key_range_id" in scopes:
        range_id = values["partition_key_range_id"]
        if not isinstance(range_id, str):
            raise TypeError("partition_key_range_id must be a string.")
        if not range_id:
            raise ValueError("partition_key_range_id must be a nonempty string.")
        result["range_id"] = range_id
    if "partition_key" in scopes:
        result["partition_key"] = _key_components(values["partition_key"])
    if "feed_range" in scopes:
        result["feed_range"] = list(_feed_range(values["feed_range"]))
    return result


def _scope_prefix(feed):
    scope = {name: value for name, value in feed.items() if name != "start" and value is not None}
    encoded = json.dumps(scope, separators=(",", ":"), allow_nan=False).encode()
    return "cf2." + base64.urlsafe_b64encode(encoded).decode("ascii") + "."


def _resume(token, requested, explicit_mode):
    if not isinstance(token, str):
        raise TypeError("change-feed continuation must be a string or None.")
    invalid = "Invalid change-feed continuation. Use a token returned by the change feed."
    if not token.startswith("cf2."):
        raise ValueError(invalid)
    encoded, _, position = token[4:].partition(".")
    try:
        scope = json.loads(base64.b64decode(encoded, altchars=b"-_", validate=True))
        if not isinstance(scope, dict) or not position.startswith(("c1.", "c2.")):
            raise ValueError(invalid)
        values = {"mode": scope["mode"]}
        if "partition_key" in scope:
            if not isinstance(scope["partition_key"], list):
                raise ValueError(invalid)
            values["partition_key"] = scope["partition_key"]
        if "feed_range" in scope:
            if not isinstance(scope["feed_range"], list):
                raise ValueError(invalid)
            low, high = scope["feed_range"]
            values["feed_range"] = {"Range": {"min": low, "max": high}}
        saved = _settings(values)
        if "range_id" in scope:
            if not saved["feed_range"] or not isinstance(scope["range_id"], str) or not scope["range_id"]:
                raise ValueError(invalid)
            saved["range_id"] = scope["range_id"]
        if _scope_prefix(saved) != "cf2." + encoded + ".":
            raise ValueError(invalid)
    except (KeyError, TypeError, ValueError, RecursionError) as error:
        raise ValueError(invalid) from error
    if explicit_mode and requested["mode"] != saved["mode"]:
        raise ValueError("Change-feed continuation does not match the requested mode.")
    for name in ("partition_key", "feed_range", "range_id"):
        # JSON booleans and numbers are distinct partition keys, unlike False and 0 in Python.
        if requested.get(name) is not None and json.dumps(requested[name]) != json.dumps(saved.get(name)):
            if name == "feed_range" and saved.get(name):
                low, high = requested[name]
                if canonical_epk(low, name) == canonical_epk(high, name) == canonical_epk(saved[name][0], name):
                    # The same point can be written in more than one form. The binding compares the exact ranges.
                    continue
            raise ValueError("Change-feed continuation does not match the requested scope.")
    return saved, position


class ChangeFeedConfig:
    """Check the arguments of one ``query_items_change_feed`` call.

    :param ~azure.cosmos.ContainerProxy proxy: The container to read.
    :param dict kwargs: The options passed to the public method.
    """

    operation = OPERATION

    def __init__(self, proxy, kwargs):
        supplied = list(validate_feed_options(OPERATION, kwargs))
        _reject_unsupported(kwargs, supplied)
        self.connection = proxy.client_connection
        self.logging = PageLogging()
        self.client = getattr(self.connection, "item_client", None)
        if self.client is None:
            raise RuntimeError(f"{OPERATION} requires a container client created from a CosmosClient.")
        for options in supplied:
            _reject_options(OPERATION, options.keys() - _OPTIONS - {"maxItemCount", "continuation", "partitionKey"})
        _, chosen = take_options(kwargs)
        options = deepcopy(dict(chosen or {}))
        if "partitionKey" in options:
            if "partition_key" in kwargs:
                raise TypeError(f"{OPERATION} partition key supplied more than once; use partition_key once.")
            kwargs["partition_key"] = options.pop("partitionKey")
        requested = {key: kwargs.pop(key) for key in _SETTINGS if key in kwargs}
        for key, replacement in (("partition_key_range_id", "feed_range"), ("is_start_from_beginning", "start_time")):
            if key in requested:
                warnings.warn(f"'{key}' is deprecated; use '{replacement}'.", DeprecationWarning,
                              stacklevel=_caller_stacklevel())
        self.tracing = {
            key: deepcopy(kwargs[key]) if key in ("tracing_options", "tracing_attributes") else kwargs[key]
            for key in ("tracing_options", "tracing_attributes") if key in kwargs
        }

        def take(public, internal):
            nested, explicit = options.pop(internal, None), kwargs.pop(public, None)
            return nested if explicit is None else explicit

        self.token = take("continuation", "continuation")
        self.requested = _settings(requested)
        self.explicit_mode = requested.get("mode") is not None
        self.initial = self.resolve(self.token)
        count = take("max_item_count", "maxItemCount")
        fan_out = max_fan_out(OPERATION, kwargs.pop("max_fan_out", None))
        # A timeout keyword wins even when it is None, and None means the client's default.
        timeout = options.pop("timeout", None)
        timeout = kwargs.pop("timeout") if "timeout" in kwargs else timeout
        kwargs["timeout"] = self.client._default_timeout if timeout is None else timeout
        _reject_options(OPERATION, (options.keys() - _OPTIONS) | (kwargs.keys() - _COMMON_KEYWORDS))
        kwargs["request_options"] = options
        headers, settings, _ = item_settings(kwargs, self.connection.default_headers, operation=OPERATION,
                                            client_headers=self.client._config["headers"])
        count = _page_size(OPERATION, count, headers.pop("x-ms-max-item-count", None))
        self.timeout = settings.timeout_seconds
        self.prepared = PreparedFeed(
            OPERATION, proxy.container_link, b"", BindingPartitionKey("cross_partition"),
            None, headers,
            replace(settings, query=QuerySettings(max_item_count=count)),
            max_fan_out=fan_out,
        )

    def resolve(self, token):
        if token is None:
            return self.requested, None
        return _resume(token, self.requested, self.explicit_mode)


class ChangeFeedPageState(FeedPageState):
    """Keep the settings and the position of one change-feed page iterator.

    :param ChangeFeedConfig config: The settings supplied when the pager was created.
    :param CaseInsensitiveDict headers: Where to store the latest page's response headers.
    :param str token: A saved continuation token, or None for a new feed.
    """

    def __init__(self, config, headers, token):
        super().__init__(config, headers, token)
        self.feed, self.token = config.initial if token == config.token else config.resolve(token)
        body = dict(self.feed)
        requested = config.requested["feed_range"]
        if requested is not None and requested != self.feed["feed_range"]:
            body["requested_range"] = requested
        key = body.pop("partition_key")
        if body["feed_range"] is not None:
            body.pop("range_id", None)
        self.prepared = replace(
            config.prepared, body_bytes=json.dumps(body, separators=(",", ":")).encode(),
            partition_key=BindingPartitionKey("cross_partition") if key is None
            else binding_partition_key(key),
        )
        self.prefix = None
        # A timestamp's first empty response can just establish the starting position.
        self.empty_ranges = None if self.token is None and self.feed["start"] not in ("Now", "Beginning") else []
        self.no_changes = False
        self.empty_positions = None

    def page_request(self):
        return self.prepared, self.token

    def start_progress_check(self):
        self.empty_positions = {}

    def _check_progress(self, response, position):
        _, covered = self.cursor.change_feed_ranges()
        if response.status_code == 304:
            self.empty_positions.pop(covered, None)
            return
        # The whole-feed continuation can change just because the cursor rotated to another range.
        marker = response.headers.get("etag") if covered is not None else None
        marker = marker or position
        previous, count = self.empty_positions.get(covered, (None, 0))
        count = count + 1 if marker == previous else 1
        if count >= 3:
            raise DecodeError(
                message="The change feed made no progress after three empty pages at the same range position. "
                        "Start a new change feed with continuation=error.continuation_token.",
                response=response,
            )
        self.empty_positions[covered] = marker, count

    def caught_up(self):
        if self.done:
            return True
        if self.empty_ranges is None:
            self.empty_ranges = []
            return False
        if not self.no_changes:
            return False
        scope, covered = self.cursor.change_feed_ranges()
        if covered is None:
            raise RuntimeError("Cannot determine which range the empty change-feed page covered.")
        low, high = covered
        remaining = []
        for start, end in self.empty_ranges:
            if end < low or start > high:
                remaining.append((start, end))
            else:
                low, high = min(low, start), max(high, end)
        remaining.append((low, high))
        self.empty_ranges = remaining
        return low <= scope[0] and high >= scope[1]

    def failed_message(self):
        return ("Change feed pager failed. Start a new change feed. If you saved a continuation token after "
                "processing a page, resume from that token. Otherwise, choose a starting point. "
                "Starting from 'Now' reads only future changes.")

    def accepts(self, status_code):
        # 304 means there are no new changes.
        return status_code == 304 or super().accepts(status_code)

    def consume(self, response, deadline):
        headers = response.headers
        position = headers.get("x-ms-continuation")
        if not isinstance(position, str) or not position:
            raise ValueError("The change-feed response did not include a continuation token.")
        body, rows = {}, []
        if response.status_code != 304:
            body = response.json()
            rows = body.get("Documents") if isinstance(body, dict) else None
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            raise ValueError("The change feed response did not contain a valid list of items.")
        for index, row in enumerate(rows):
            # A plain document can itself have a field named "current" or "metadata".
            if not row or not row.keys() <= _CHANGE_FIELDS:
                rows[index] = {"current": row}
            elif self.feed["mode"] == "LatestVersion" and not isinstance(row.get("current"), dict):
                raise ValueError("The change feed response did not contain a valid latest version of an item.")
        if self.prefix is None:
            scope = self.feed
            if "range_id" in scope and scope["feed_range"] is None:
                bounds, _ = self.cursor.change_feed_ranges()
                scope = dict(scope, feed_range=list(bounds))
            self.prefix = _scope_prefix(scope)
        _remaining(deadline)
        if not rows and self.empty_positions is not None and self.cursor.has_more:
            self._check_progress(response, position)
        headers["x-ms-continuation"] = self.prefix + position
        self.capture(headers, body)
        self.headers.clear()
        self.headers.update(self.page.headers)
        self.token = position
        self.delivered = headers["x-ms-continuation"]
        # Only 304 means no more changes. A 200 page can be empty while changes remain.
        self.no_changes = response.status_code == 304
        if not self.no_changes:
            self.empty_ranges = []
        self.done = not self.cursor.has_more
        if self.done:
            self.cursor = None
        return rows


class ChangeFeedPageIterator(FeedPageIterator):
    def __init__(self, config, headers, continuation_token=None):  # pylint: disable=super-init-not-called
        token = config.token if continuation_token is None else continuation_token
        self.state = ChangeFeedPageState(config, headers, token)

    def __next__(self):
        state = self.state
        with state.fetching() as deadline:
            if state.done:
                raise StopIteration
            rows = _FETCH[OPERATION](state, deadline, **state.config.tracing)
        return iter(rows)

    next = __next__


class _ChangeFeedItems(CosmosItemPaged):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._pages = None
        self._items = iter(())
        self._finished = False

    def __next__(self):
        if self._finished:
            raise StopIteration
        if self._pages is None:
            self._pages = self.by_page()
        for row in self._items:
            return row
        self._pages.state.start_progress_check()
        for page in self._pages:
            self._items = page
            for row in self._items:
                return row
            if self._pages.state.caught_up():
                break
        self._finished = True
        self._pages = None
        raise StopIteration

    next = __next__


def change_feed_pager(proxy, kwargs):
    config = ChangeFeedConfig(proxy, kwargs)
    headers = CaseInsensitiveDict()
    return _ChangeFeedItems(config, headers, page_iterator_class=ChangeFeedPageIterator, response_headers=headers)
