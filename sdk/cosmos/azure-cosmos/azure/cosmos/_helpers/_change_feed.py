# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Read changes one page at a time.

A ``cf1.`` token records the container, feed settings and inner continuation
token. Resume with that token to poll for changes after the iterator ends.
"""

from __future__ import annotations

import base64
import binascii
import json
import math
import warnings
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timezone
from typing import Any, Mapping, Optional

from azure.core.paging import PageIterator
from azure.core.utils import CaseInsensitiveDict

from .._backend.contracts import PreparedPageRequest, BackendPage
from .._backend.operations import OP_QUERY_ITEMS_CHANGE_FEED
from .._cosmos_responses import CosmosItemPaged
from .._telemetry import trace_operation
from ..partition_key import (
    NonePartitionKeyValue,
    NullPartitionKeyValue,
    _Empty,
    _Undefined,
)
from ._partition_key import (
    normalize_partition_key,
    query_partition_key_components,
    serialize_partition_key_for_continuation,
)
from .._backend.partition_key_input import BindingPartitionKey
from ._feed_paging import FeedConfig, FeedPageState, drop_unset_feed_options, normalize_feed_range
from ._response_parse import page_to_backend_response, process_backend_response, validate_response_hook_is_synchronous

_TOKEN_PREFIX = "cf1."
_SETTINGS = (
    "mode",
    "start_time",
    "partition_key",
    "feed_range",
    "partition_key_range_id",
    "is_start_from_beginning",
)


def _decode_continuation_payload(token: str, *, urlsafe: bool = False) -> dict[str, Any]:
    """Decode the base64 JSON part of a saved continuation token.

    :param str token: The token text after its prefix. Missing base64 padding is allowed.
    :keyword bool urlsafe: True when the text uses the URL-safe base64 alphabet.
    :return: The decoded JSON object.
    :rtype: dict[str, Any]
    :raises ValueError: The text is not base64 JSON, or the JSON is not an object.
    """
    try:
        value = json.loads(
            base64.b64decode(
                token + "=" * (-len(token) % 4),
                altchars=b"-_" if urlsafe else None,
                validate=True,
            )
        )
    except (ValueError, UnicodeError, binascii.Error) as error:
        raise ValueError("Invalid change-feed continuation.") from error
    if not isinstance(value, dict):
        raise ValueError("Invalid change-feed continuation.")
    return value


def _normalize_change_feed_settings(values: dict[str, Any]) -> dict[str, Any]:
    """Check the change-feed keywords and return them in one standard form.

    The checks are:

    1. ``mode`` is LatestVersion (the default) or AllVersionsAndDeletes.
    2. When ``is_start_from_beginning`` is ``True``, omit ``start_time``. When it is ``False``,
       ``start_time`` still applies.
    3. The start is "Now" (the default), "Beginning" or a datetime. A datetime is stored in UTC.
    4. At most one of ``partition_key``, ``feed_range`` and ``partition_key_range_id`` is given.
       ``partition_key=None`` counts: it selects items whose partition key is null.
    5. AllVersionsAndDeletes starts from "Now" and does not use ``partition_key_range_id``.
    6. ``partition_key_range_id`` is a nonempty string.
    7. ``partition_key`` has one to three components. Use JSON scalar values; floats must be finite.
       Pass ``partition_key=None`` for a JSON null key or ``partition_key=NonePartitionKeyValue``
       for a missing key.

    :param dict[str, Any] values: The change-feed keywords, by keyword name.
    :return: A dictionary with ``mode``, ``start``, ``partition_key`` and ``feed_range``,
        plus ``range_id`` when ``partition_key_range_id`` was given.
    :rtype: dict[str, Any]
    :raises ValueError: A value is not valid or two keywords conflict.
    :raises TypeError: A value has the wrong type, such as a ``mode`` that is not a string or an
        ``is_start_from_beginning`` that is not a bool.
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
        key
        for key in ("partition_key", "feed_range", "partition_key_range_id")
        if key in values and (key == "partition_key" or values[key] is not None)
    ]
    if len(scopes) > 1:
        raise ValueError("partition_key, feed_range and partition_key_range_id are exclusive.")
    if mode == "AllVersionsAndDeletes" and (start != "Now" or "partition_key_range_id" in scopes):
        raise ValueError("AllVersionsAndDeletes must start from 'Now' and cannot use partition_key_range_id.")
    result: dict[str, Any] = {
        "mode": mode,
        "start": start,
        "partition_key": None,
        "feed_range": None,
    }
    if "partition_key_range_id" in scopes:
        range_id = values["partition_key_range_id"]
        if not isinstance(range_id, str):
            raise TypeError("partition_key_range_id must be a string.")
        if not range_id:
            raise ValueError("partition_key_range_id must be a nonempty string.")
        result["range_id"] = range_id
    if "partition_key" in scopes:
        key = values["partition_key"]
        if key is NullPartitionKeyValue:
            key = None
        if key is NonePartitionKeyValue:
            key = _Undefined()
        components = key if isinstance(key, (list, tuple)) else [key]
        if any(
            not (value is None or isinstance(value, (str, int, float, bool, _Empty, _Undefined)))
            for value in components
        ):
            raise TypeError("partition_key components must be JSON scalar values.")
        if not 1 <= len(components) <= 3 or any(
            isinstance(value, float) and not math.isfinite(value) for value in components
        ):
            raise ValueError("partition_key must contain one to three JSON scalar components.")
        result["partition_key"] = (
            normalize_partition_key(key) if isinstance(key, _Empty) else query_partition_key_components(components)
        )
    if "feed_range" in scopes:
        result["feed_range"] = normalize_feed_range(values["feed_range"])
    return result


def _validate_change_feed_options(options: Mapping[str, Any], kwargs: Mapping[str, Any]) -> None:
    """Reject options that change feed does not support, checking them in a fixed order.

    :param options: The request options, using their internal names.
    :type options: Mapping[str, Any]
    :param kwargs: The keywords left after the options were read.
    :type kwargs: Mapping[str, Any]
    :return: None.
    :rtype: None
    :raises TypeError: The call passed an option that change feed does not support.
    """
    if "disableRUPerMinuteUsage" in options:
        raise TypeError(
            "query_items_change_feed() does not accept disable_ru_per_minute_usage "
            "(disableRUPerMinuteUsage); omit this option. "
            "The SDK does not support per-request RU-per-minute usage control."
        )
    if "offerEnableRUPerMinuteThroughput" in options:
        raise TypeError(
            "query_items_change_feed() does not accept offer_enable_ru_per_minute_throughput "
            "(offerEnableRUPerMinuteThroughput); omit this option. "
            "Change-feed reads do not configure container throughput."
        )
    if "retry_write" in options:
        raise TypeError(
            "query_items_change_feed() does not accept retry_write; omit this option. "
            "It applies to writes, not change-feed reads. The SDK retries reads itself."
        )
    if "responsePayloadOnWriteDisabled" in options:
        raise TypeError(
            "query_items_change_feed() does not accept no_response (responsePayloadOnWriteDisabled); "
            "omit this option. It applies to write responses, not change-feed reads."
        )
    if "queryVersion" in options:
        raise TypeError(
            "query_items_change_feed() does not accept query_version (queryVersion); "
            "omit this option. Change feed does not use a SQL query version."
        )
    if "supportedQueryFeatures" in options:
        raise TypeError(
            "query_items_change_feed() does not accept supported_query_features (supportedQueryFeatures); "
            "omit this option. Change feed does not use a SQL query plan."
        )
    if "isQueryPlanRequest" in options:
        raise TypeError(
            "query_items_change_feed() does not accept is_query_plan_request (isQueryPlanRequest); "
            "omit this option. Change feed does not use a SQL query plan."
        )
    if "contentType" in options:
        raise TypeError(
            "query_items_change_feed() does not accept content_type (contentType); "
            "omit this option. The SDK sets Content-Type itself."
        )
    if "accessCondition" in options:
        raise TypeError(
            "query_items_change_feed() does not accept access_condition (accessCondition); "
            "omit this option. To resume, use continuation instead, "
            "with a token returned by query_items_change_feed."
        )
    if "proxy" in kwargs or "proxy" in options:
        raise TypeError(
            "query_items_change_feed() does not accept per-call proxy; omit this option. "
            "Set the proxy through environment variables and allow it "
            "with ConnectionPoolOptions.proxy_allowed on the client's CosmosRuntime."
        )
    if "stream" in kwargs or "stream" in options:
        raise TypeError(
            "query_items_change_feed() does not accept stream; response bodies are always buffered. "
            "Omit this option; paging still works."
        )
    for name in (
        "retry_total", "retry_connect", "retry_read", "retry_status",
        "retry_backoff_factor", "retry_backoff_max", "retry_on_methods",
    ):
        if name in kwargs or name in options:
            raise TypeError(
                f"query_items_change_feed() does not accept per-call {name}; "
                "omit this option; the SDK retries reads itself."
            )
    if "connection_timeout" in kwargs or "connection_timeout" in options:
        raise TypeError(
            "query_items_change_feed() does not accept per-call connection_timeout; "
            "configure ConnectionPoolOptions.connection_timeout on the client's CosmosRuntime instead."
        )


class ChangeFeedConfig(FeedConfig):
    """Settings for one ``query_items_change_feed`` call.

    The keywords and any continuation token are checked when the call is made,
    so a wrong argument fails before any request is sent.
    """

    def __init__(self, proxy: Any, kwargs: dict[str, Any]) -> None:
        context = proxy._client_context
        if context is None:
            raise RuntimeError(
                "query_items_change_feed requires a container client created from a CosmosClient."
            )
        validate_response_hook_is_synchronous(kwargs.get("response_hook"), OP_QUERY_ITEMS_CHANGE_FEED)
        # A scope must not disappear when request_options takes precedence over feed_options.
        for name in ("request_options", "feed_options"):
            options = kwargs.get(name)
            if options is None:
                continue
            if not isinstance(options, Mapping):
                raise TypeError(f"query_items_change_feed {name} must be a mapping or None.")
            if "partitionKey" in options:
                if "partition_key" in kwargs:
                    raise TypeError(
                        "query_items_change_feed partition key supplied more than once; use partition_key once."
                    )
                options = dict(options)
                kwargs["partition_key"] = options.pop("partitionKey")
                kwargs[name] = options
        shadowed = kwargs.get("feed_options") if "request_options" in kwargs else None
        self.requested = {key: deepcopy(kwargs.pop(key)) for key in _SETTINGS if key in kwargs}
        for key, replacement in (
            ("partition_key_range_id", "feed_range"),
            ("is_start_from_beginning", "start_time"),
        ):
            if key in self.requested:
                # Level 5 is the customer app's call. Between it and this line are
                # query_items_change_feed in the helper, the container method and the
                # tracing decorator on that method.
                warnings.warn(
                    f"'{key}' is deprecated; use '{replacement}'.",
                    DeprecationWarning,
                    stacklevel=5,
                )
        super().__init__(
            proxy, kwargs, operation=OP_QUERY_ITEMS_CHANGE_FEED,
            adapter=context.adapter,
        )
        if shadowed:
            shadowed = drop_unset_feed_options(shadowed, OP_QUERY_ITEMS_CHANGE_FEED)
            _validate_change_feed_options(shadowed, {})
            self._validate_option_mapping({}, shadowed, supports_cache_staleness=False)
        # Check the settings and any token now, so a wrong argument fails before
        # any request. The page state resolves them again when paging starts.
        self.resolve(self.options.get("continuation"))

    def _validate_options(self, kwargs: dict[str, Any], supports_cache_staleness: bool) -> None:
        """Run the change-feed checks first, then the checks shared by all feeds.

        :param dict[str, Any] kwargs: The keywords left after the options were read.
        :param bool supports_cache_staleness: Whether this feed accepts max_integrated_cache_staleness_in_ms.
        :return: None.
        :rtype: None
        """
        _validate_change_feed_options(self.options, kwargs)
        super()._validate_options(kwargs, supports_cache_staleness)

    def resolve(self, token: Optional[str]) -> tuple[dict[str, Any], Optional[str]]:
        """Return the feed settings and the inner token to send.

        Without a token, check the requested keywords. With a token created by this
        SDK for this container, restore its saved settings; keywords passed with the
        token are ignored. Any other token raises ValueError.

        :param str or None token: A continuation token to resume from, or None for a new feed.
        :return: The checked feed settings and the inner token, or None for a new feed.
        :rtype: tuple[dict[str, Any], str or None]
        """
        if token is None:
            return _normalize_change_feed_settings(self.requested), None
        if not isinstance(token, str):
            raise TypeError("change-feed continuation must be a string or None.")
        if not token:
            raise ValueError("change-feed continuation must be a nonempty string or None.")
        if token.startswith(_TOKEN_PREFIX):
            saved = _decode_continuation_payload(token[len(_TOKEN_PREFIX) :], urlsafe=True)
            if (
                saved.get("backend") != "rust"
                or saved.get("container") != self.proxy.container_link
            ):
                raise ValueError(
                    "This continuation token cannot be used here. "
                    "Use a token returned by query_items_change_feed for this container."
                )
            settings, inner = saved.get("settings"), saved.get("token")
            if not isinstance(settings, dict) or not isinstance(inner, str) or not inner:
                raise ValueError("Invalid change-feed continuation.")
            if (
                settings.get("mode") not in ("LatestVersion", "AllVersionsAndDeletes")
                or set(settings) - {"mode", "start", "partition_key", "feed_range", "range_id"}
            ):
                raise ValueError("Invalid change-feed continuation settings.")
            # Check the saved settings by rebuilding the original keywords. The
            # inner token is passed on without being decoded.
            values: dict[str, Any] = {
                "mode": settings.get("mode"),
                "start_time": settings.get("start"),
            }
            if values["start_time"] not in ("Now", "Beginning"):
                try:
                    values["start_time"] = datetime.fromisoformat(values["start_time"])
                except (TypeError, ValueError) as error:
                    raise ValueError("Invalid change-feed continuation start.") from error
            if settings.get("partition_key") is not None:
                try:
                    components = json.loads(settings["partition_key"])
                except (TypeError, ValueError) as error:
                    raise ValueError("Invalid change-feed continuation partition key.") from error
                if not isinstance(components, list):
                    raise ValueError("Invalid change-feed continuation partition key.")
                values["partition_key"] = [_Undefined() if component == {} else component for component in components]
            if settings.get("feed_range") is not None:
                interval = settings["feed_range"]
                if not isinstance(interval, list) or len(interval) != 2:
                    raise ValueError("Invalid change-feed continuation range.")
                values["feed_range"] = {"Range": {"min": interval[0], "max": interval[1]}}
            if "range_id" in settings:
                values["partition_key_range_id"] = settings["range_id"]
            normalized = _normalize_change_feed_settings(values)
            if not inner.startswith(("c1.", "c2.")):
                raise ValueError("Invalid change-feed continuation.")
            return normalized, inner
        if token.startswith(("c1.", "c2.")):
            raise ValueError(
                "This continuation token cannot be used directly. "
                "Use a token returned by query_items_change_feed."
            )
        raise ValueError(
            "This continuation token is not supported. Use a token returned by query_items_change_feed."
        )


class ChangeFeedPageState(FeedPageState):
    """Keep the feed settings, the inner token and the polling progress of one page iterator."""

    config: ChangeFeedConfig
    PAGER_NAME = "change-feed"
    FAILED_MESSAGE = "change-feed pager failed; start a new change feed with the last delivered continuation token."

    def __init__(
        self,
        config: ChangeFeedConfig,
        headers: CaseInsensitiveDict,
        token: Optional[str],
    ) -> None:
        super().__init__(config, headers, token)
        self.settings, self.inner_token = config.resolve(token)
        # For a new feed that starts at a given time, an empty first response is not
        # returned to the caller; the SDK fetches once more within the same page.
        self.initial_time_poll = self.inner_token is None and self.settings["start"] not in ("Now", "Beginning")
        self.poll_again = False

    def prepared_page(self, deadline: Optional[float]) -> PreparedPageRequest:
        return replace(
            self.config.prepared(self.inner_token, self.cursor, deadline),
            op=OP_QUERY_ITEMS_CHANGE_FEED,
            change_feed={key: value for key, value in self.settings.items() if key != "partition_key"},
            partition_key=self.settings["partition_key"] or BindingPartitionKey("cross_partition"),
        )

    def encode_continuation_token(self, inner: str) -> str:
        """Encode the feed settings and inner continuation token for the current container.

        :param str inner: The continuation token from the page response.
        :return: "cf1." followed by URL-safe base64 JSON holding the container link,
            the feed settings and the inner token.
        :rtype: str
        """
        persisted_settings = dict(self.settings)
        key = persisted_settings["partition_key"]
        if isinstance(key, BindingPartitionKey):
            persisted_settings["partition_key"] = serialize_partition_key_for_continuation(key)
        # "backend": "rust" is part of the saved token format. resolve() checks it,
        # so changing it would break tokens that customers have saved.
        payload = {
            "backend": "rust",
            "container": self.config.proxy.container_link,
            "settings": persisted_settings,
            "token": inner,
        }
        encoded = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        return _TOKEN_PREFIX + base64.urlsafe_b64encode(encoded).decode("ascii").rstrip("=")

    def parse(self, page: BackendPage) -> list[dict[str, Any]]:
        """Turn one response into rows and save the new continuation token.

        LatestVersion returns each record's current item. AllVersionsAndDeletes
        returns the full change records. An empty item list is valid. An HTTP 304
        (no new changes) also gives no rows.

        :param BackendPage page: The change-feed page to parse.
        :return: The rows of this response.
        :rtype: list[dict[str, Any]]
        :raises ValueError: The continuation token is missing, the item list is malformed,
            or a record is invalid.
        """
        result = process_backend_response(page_to_backend_response(page), response_state=self.config.response_state)
        if not page.continuation:
            raise ValueError("The change-feed response did not include a continuation token.")
        rows = [] if page.status_code == 304 else result.get("Documents")
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            raise ValueError("The change feed response did not contain a valid list of items.")
        if self.settings["mode"] == "LatestVersion":
            if any(not isinstance(row.get("current"), dict) for row in rows):
                raise ValueError("The change feed response did not contain a valid latest version of an item.")
            rows = [row["current"] for row in rows]
        self.capture(result.get_response_headers(), result)
        self.inner_token = page.continuation
        self.token = self.encode_continuation_token(self.inner_token)
        self.poll_again = self.initial_time_poll and not rows
        self.initial_time_poll = False
        return rows

    def finish(
        self, rows: list[dict[str, Any]], deadline: Optional[float], *, notify_hook: bool = True
    ) -> tuple[Optional[str], list[dict[str, Any]]]:
        # ETags describe the final response, not an earlier bootstrap poll.
        if self.responses and "etag" not in self.captured:
            self.accumulated.headers.pop("etag", None)
        result = super().finish(rows, deadline, notify_hook=notify_hook)
        # An empty page means the feed has caught up, so it ends this iterator.
        self.done = not rows
        if self.done:
            self.cursor = None
        return result


@trace_operation(
    binding_operation="query_items_change_feed",
    operation_name="query_items_change_feed",
    name_of_span="ContainerProxy.query_items_change_feed.fetch",
)
def _fetch_rust_page(
    config: ChangeFeedConfig,
    state: ChangeFeedPageState,
    deadline: Optional[float],
    **_tracing_kwargs: Any,
) -> Optional[tuple[Optional[str], list[dict[str, Any]]]]:
    """Fetch one response and return its page.

    Returns None when the response was the empty first response of a time-based
    feed, so the caller fetches again.

    :param ChangeFeedConfig config: The settings of this change-feed call.
    :param ChangeFeedPageState state: The progress of this page iterator.
    :param float or None deadline: The time limit for the whole page, as a monotonic clock value.
    :return: The continuation token and rows of the page, or None to fetch again.
    :rtype: tuple[str or None, list[dict]] or None
    """
    pages = config.adapter.execute_pages(state.prepared_page(deadline), deadline=deadline)
    try:
        page = next(pages)
    except StopIteration as error:
        raise RuntimeError("The change feed ended before the expected page was returned.") from error
    finally:
        pages.close()
    rows = state.parse(page)
    return None if state.poll_again else state.finish(rows, deadline)


class ChangeFeedPageIterator(PageIterator):
    """Page iterator for ``query_items_change_feed``.

    Only one page fetch can run at a time. After a retryable setup error, try again
    with the same iterator. If the iterator is no longer usable, start a new one
    from the last continuation token you received.
    """

    def __init__(
        self,
        config: ChangeFeedConfig,
        headers: CaseInsensitiveDict,
        continuation_token: Optional[str] = None,
    ) -> None:
        token = continuation_token if continuation_token is not None else config.options.get("continuation")
        self.state = ChangeFeedPageState(config, headers, token)
        super().__init__(self._fetch, self._unpack, continuation_token=token)

    @staticmethod
    def _unpack(value: tuple[Optional[str], list[dict[str, Any]]]) -> Any:
        # azure-core types this callback as never receiving the None it sends
        # to mark the end of iteration, so the annotation here is narrower than
        # what can actually arrive. The value is passed straight through.
        return value

    def _fetch(self, _token: Optional[str]) -> tuple[Optional[str], list[dict[str, Any]]]:
        state = self.state
        if state.done:
            raise StopIteration
        state.acquire_fetch_lock()
        try:
            config, deadline = state.config, state.config.deadline()
            state.begin()
            while True:
                result = _fetch_rust_page(config, state, deadline, **config.recording_options.kwargs)
                if result is not None:
                    return result
        except BaseException as error:
            state.invalidate(error)
            raise
        finally:
            state.lock.release()


def query_items_change_feed(proxy: Any, kwargs: dict[str, Any]) -> CosmosItemPaged:
    """Return a change-feed pager. No request is sent until the first page is read.

    :param Any proxy: The container proxy.
    :param dict[str, Any] kwargs: The change-feed keywords; this function removes the ones it uses.
    :return: A change-feed pager.
    :rtype: ~azure.core.paging.ItemPaged
    """
    config = ChangeFeedConfig(proxy, kwargs)
    headers = CaseInsensitiveDict()
    return CosmosItemPaged(
        config,
        headers,
        page_iterator_class=ChangeFeedPageIterator,
        response_headers=headers,
    )
