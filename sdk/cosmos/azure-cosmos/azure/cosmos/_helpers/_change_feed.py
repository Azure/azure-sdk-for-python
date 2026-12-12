# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Read a container's change feed one page at a time.

A continuation token that starts with ``cf1.`` holds the container, the feed
settings and the position in the feed. Pass it back to resume the feed.
"""
from __future__ import annotations

import base64
import binascii
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timezone
import json
import math
import sys
import warnings

from azure.core.utils import CaseInsensitiveDict

from .._backend._item_request import item_settings, normalize_key_component
from .._backend.item_client import _remaining
from .._backend.partition_key_input import BindingPartitionKey
from .._backend.request_settings import QuerySettings
from .._cosmos_responses import CosmosItemPaged
from .._response_decoding import decode_response_body
from ..partition_key import NonePartitionKeyValue, NullPartitionKeyValue, _Empty, _Undefined
from ._feed_options import take_options, validate_feed_options
from ._feed_paging import _FETCH, FeedPageIterator, FeedPageState
from ._feed_request import _COMMON_KEYWORDS, PreparedFeed, _feed_range, _page_size, _reject_options

OPERATION = "query_items_change_feed"
_TOKEN_PREFIX = "cf1."
_SETTINGS = ("mode", "start_time", "partition_key", "feed_range", "partition_key_range_id", "is_start_from_beginning")
_OPTIONS = {
    "sessionToken", "initialHeaders", "priorityLevel", "throughputBucket", "excludedLocations", "timeout",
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


def _caller_stacklevel():
    """Find the application code that should receive the deprecation warning.

    :return: Stack level of the first caller outside the SDK and azure-core.
    :rtype: int
    """
    frame, level = sys._getframe(1), 1  # pylint: disable=protected-access
    while frame is not None and frame.f_globals.get("__name__", "").startswith(("azure.cosmos.", "azure.core.")):
        frame, level = frame.f_back, level + 1
    return level


def _reject_unsupported(kwargs, supplied):
    for names, reason in _UNSUPPORTED.items():
        if any(name in kwargs or any(name in options for options in supplied) for name in names):
            message = f"{OPERATION}() does not accept {names[0]}; omit this option."
            raise TypeError(f"{message} {reason}" if reason else message)


def _key_components(key):
    """Check a partition key and return it as a list that can be saved in a token.

    An empty dict in the list stands for a missing value.

    :param object key: The caller's partition key.
    :return: Its components in order.
    :rtype: list
    """
    if key is NullPartitionKeyValue:
        key = None
    if key is NonePartitionKeyValue:
        key = _Undefined()
    components = list(key) if isinstance(key, (list, tuple)) else [key]
    if any(not (value is None or isinstance(value, (str, int, float, bool, _Empty, _Undefined)))
           for value in components):
        raise TypeError("partition_key components must be JSON scalar values.")
    if not 1 <= len(components) <= 3 or any(
        isinstance(value, float) and not math.isfinite(value) for value in components
    ):
        raise ValueError("partition_key must contain one to three JSON scalar components.")
    return [{} if isinstance(value, _Undefined) else None if isinstance(value, _Empty) else value
            for value in components]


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
    :return: Settings that can be saved in the continuation token.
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


def _decode_token(text):
    try:
        decoded = base64.b64decode(text + "=" * (-len(text) % 4), altchars=b"-_", validate=True)
        if base64.urlsafe_b64encode(decoded).rstrip(b"=") != text.encode("ascii"):
            raise ValueError("Invalid change-feed continuation.")
        value = json.loads(decoded)
    except (ValueError, UnicodeError, binascii.Error) as error:
        raise ValueError("Invalid change-feed continuation.") from error
    if not isinstance(value, dict):
        raise ValueError("Invalid change-feed continuation.")
    return value


class ChangeFeedConfig:
    """Check the arguments of one ``query_items_change_feed`` call.

    Every argument and any continuation token is checked when the call is made,
    so a wrong argument fails before any request is sent.

    :param ~azure.cosmos.ContainerProxy proxy: The container to read.
    :param dict kwargs: The options passed to the public method.
    """

    operation = OPERATION

    def __init__(self, proxy, kwargs):
        supplied = list(validate_feed_options(OPERATION, kwargs))
        _reject_unsupported(kwargs, supplied)
        self.container_link = proxy.container_link
        self.connection = proxy.client_connection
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
        self.requested = {key: deepcopy(kwargs.pop(key)) for key in _SETTINGS if key in kwargs}
        for key, replacement in (("partition_key_range_id", "feed_range"), ("is_start_from_beginning", "start_time")):
            if key in self.requested:
                warnings.warn(f"'{key}' is deprecated; use '{replacement}'.", DeprecationWarning,
                              stacklevel=_caller_stacklevel())
        self.tracing = {
            key: deepcopy(kwargs[key]) if key in ("tracing_options", "tracing_attributes") else kwargs[key]
            for key in ("tracing_options", "tracing_attributes", "logger", "logging_enable") if key in kwargs
        }
        self.hook = kwargs.pop("response_hook", None)

        def take(public, internal):
            nested, explicit = options.pop(internal, None), kwargs.pop(public, None)
            return nested if explicit is None else explicit

        self.token = take("continuation", "continuation")
        count = take("max_item_count", "maxItemCount")
        # A timeout keyword wins even when it is None, and None means the client's default.
        timeout = options.pop("timeout", None)
        timeout = kwargs.pop("timeout") if "timeout" in kwargs else timeout
        kwargs["timeout"] = self.client._default_timeout if timeout is None else timeout
        _reject_options(OPERATION, (options.keys() - _OPTIONS) | (kwargs.keys() - _COMMON_KEYWORDS))
        kwargs["request_options"] = options
        defaults = CaseInsensitiveDict(self.connection.default_headers)
        bucket_header = "x-ms-cosmos-throughput-bucket"
        if bucket_header in defaults:
            defaults[bucket_header] = int(defaults[bucket_header])
        headers, settings, _ = item_settings(kwargs, self.hook, defaults, operation=OPERATION,
                                            client_headers=self.client._config["headers"])
        count = _page_size(OPERATION, count, headers.pop("x-ms-max-item-count", None))
        self.timeout = settings.timeout_seconds
        self.prepared = PreparedFeed(
            OPERATION, self.container_link, b"", BindingPartitionKey("cross_partition"), None, headers,
            replace(settings, query=QuerySettings(max_item_count=count)),
        )
        clear = getattr(self.hook, "clear", None)
        if callable(clear):
            clear()
        self.resolve(self.token)

    def resolve(self, token):
        """Return the feed settings and the position to resume from.

        Without a token, the call's keywords define the feed. A token returned by
        this method for the same container restores its saved settings, and any
        keywords passed with it are ignored. Any other token raises ValueError.

        :param str token: A saved continuation token, or None for a new feed.
        :return: The feed settings and saved position, if any.
        :rtype: tuple
        """
        if token is None:
            return _settings(self.requested), None
        if not isinstance(token, str):
            raise TypeError("change-feed continuation must be a string or None.")
        if not token:
            raise ValueError("change-feed continuation must be a nonempty string or None.")
        if token.startswith(("c1.", "c2.")):
            raise ValueError("This continuation token cannot be used directly. "
                             "Use a token returned by query_items_change_feed.")
        if not token.startswith(_TOKEN_PREFIX):
            raise ValueError("This continuation token is not supported. "
                             "Use a token returned by query_items_change_feed.")
        saved = _decode_token(token[len(_TOKEN_PREFIX):])
        if saved.get("container") != self.container_link:
            raise ValueError("This continuation token cannot be used here. "
                             "Use a token returned by query_items_change_feed for this container.")
        settings, position = saved.get("settings"), saved.get("token")
        if not isinstance(settings, dict) or not isinstance(position, str) or not position.startswith(("c1.", "c2.")):
            raise ValueError("Invalid change-feed continuation.")
        if settings.keys() - {"mode", "start", "partition_key", "feed_range", "range_id"}:
            raise ValueError("Invalid change-feed continuation settings.")
        values = {"mode": settings.get("mode"), "start_time": settings.get("start")}
        if values["start_time"] not in ("Now", "Beginning"):
            try:
                values["start_time"] = datetime.fromisoformat(values["start_time"])
            except (TypeError, ValueError) as error:
                raise ValueError("Invalid change-feed continuation start.") from error
        key = settings.get("partition_key")
        if key is not None:
            if not isinstance(key, list):
                raise ValueError("Invalid change-feed continuation partition key.")
            values["partition_key"] = [_Undefined() if isinstance(value, dict) and not value else value
                                       for value in key]
        interval = settings.get("feed_range")
        if interval is not None:
            if not isinstance(interval, list) or len(interval) != 2:
                raise ValueError("Invalid change-feed continuation range.")
            values["feed_range"] = {"Range": {"min": interval[0], "max": interval[1]}}
        if "range_id" in settings:
            values["partition_key_range_id"] = settings["range_id"]
        return _settings(values), position


class ChangeFeedPageState(FeedPageState):
    """Keep the settings and the position of one change-feed page iterator.

    :param ChangeFeedConfig config: The settings supplied when the pager was created.
    :param CaseInsensitiveDict headers: Where to store the latest page's response headers.
    :param str token: A saved continuation token, or None for a new feed.
    """

    def __init__(self, config, headers, token):
        super().__init__(config, headers, None)
        self.settings, self.position = config.resolve(token)
        self.token = self.delivered = token
        body = {key: value for key, value in self.settings.items() if key != "partition_key"}
        key = self.settings["partition_key"]
        self.prepared = replace(
            config.prepared,
            body_bytes=json.dumps(body, separators=(",", ":")).encode("utf-8"),
            partition_key=BindingPartitionKey("cross_partition") if key is None
            else BindingPartitionKey("components", tuple(map(normalize_key_component, key))),
        )
        # A new feed that starts at a given time can return an empty first page;
        # the SDK reads once more before returning the page.
        self.poll_again = self.position is None and self.settings["start"] not in ("Now", "Beginning")

    def failed_message(self):
        return ("Change feed pager failed. Start a new change feed. If you saved a continuation token after "
                "processing a page, resume from that token. Otherwise, choose a starting point. "
                "Starting from 'Now' reads only future changes.")

    def page_request(self):
        return self.prepared, self.position

    def accepts(self, status_code):
        # 304 means there are no new changes.
        return status_code == 304 or super().accepts(status_code)

    @property
    def continuation_token(self):
        return self.delivered

    def _encode(self, position):
        payload = {"container": self.config.container_link, "settings": self.settings, "token": position}
        encoded = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        return _TOKEN_PREFIX + base64.urlsafe_b64encode(encoded).decode("ascii").rstrip("=")

    def consume(self, response, deadline):
        headers = response.headers
        position = headers.get("x-ms-continuation")
        if not isinstance(position, str) or not position:
            raise ValueError("The change-feed response did not include a continuation token.")
        body, rows = {}, []
        if response.status_code != 304:
            body = json.loads(decode_response_body(response.body(), operation_context=OPERATION))
            rows = body.get("Documents") if isinstance(body, dict) else None
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            raise ValueError("The change feed response did not contain a valid list of items.")
        if self.settings["mode"] == "LatestVersion":
            if any(not isinstance(row.get("current"), dict) for row in rows):
                raise ValueError("The change feed response did not contain a valid latest version of an item.")
            rows = [row["current"] for row in rows]
        _remaining(deadline)
        self.capture(headers, body)
        self.position = position
        self.token = self._encode(position)
        if self.poll_again:
            self.poll_again = False
            if not rows:
                return None
        final = self.page.headers
        # An ETag describes one response, so keep it only if the last response had one.
        if "etag" not in headers:
            final.pop("etag", None)
        final["x-ms-continuation"] = self.token
        envelope = dict(body, Documents=rows)
        if "_count" in envelope:
            envelope["_count"] = len(rows)
        self.notify(final, envelope)
        self.headers.clear()
        self.headers.update(final)
        self.config.connection.last_response_headers = deepcopy(final)
        self.delivered = self.token
        # An empty page means the feed has caught up, so this iterator ends after it.
        self.done = not rows or not self.cursor.has_more
        if self.done:
            self.cursor = None
        return rows


class ChangeFeedPageIterator(FeedPageIterator):
    # Unlike other feeds, an empty change-feed page is returned before the iterator stops.
    def __init__(self, config, headers, continuation_token=None):  # pylint: disable=super-init-not-called
        token = config.token if continuation_token is None else continuation_token
        self.state = ChangeFeedPageState(config, headers, token)

    def __next__(self):
        state = self.state
        if state.done:
            raise StopIteration
        with state.fetching() as deadline:
            while True:
                rows = _FETCH[OPERATION](state, deadline, **state.config.tracing)
                if rows is not None:
                    break
        return iter(rows)

    next = __next__


def change_feed_pager(proxy, kwargs):
    config = ChangeFeedConfig(proxy, kwargs)
    headers = CaseInsensitiveDict()
    return CosmosItemPaged(config, headers, page_iterator_class=ChangeFeedPageIterator, response_headers=headers)
