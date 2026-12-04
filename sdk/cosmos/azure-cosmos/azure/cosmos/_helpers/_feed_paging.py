# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Share request settings across item feed pages. Each iterator keeps its own
cursor, continuation token and response headers.
"""

from __future__ import annotations

import threading
import time
from copy import deepcopy
from dataclasses import replace
from typing import TYPE_CHECKING, Any, Mapping, Optional

from azure.core.exceptions import AzureError
from azure.core.utils import CaseInsensitiveDict

from .._backend.capabilities import reject_removed_options, reject_unsupported_arguments
from .._backend.contracts import PreparedPageRequest, BackendPage
from .._backend.partition_key_input import BindingPartitionKey
from .._cosmos_responses import CosmosDict
from ..exceptions import CosmosClientTimeoutError
from .._operation_deadline import remaining_timeout
from .._routing.routing_range import Range
from .._telemetry import RecordingOptions
from ._response_parse import ResponseHeaderAccumulator
from ._request_settings import (
    build_request_headers_and_settings,
    compose_options_from_kwargs,
    OPTION_HEADER_NAMES,
    validate_operation_timeout,
    reject_unknown_feed_kwargs,
)
from ._response_parse import call_response_hook, page_to_backend_response, process_backend_response


if TYPE_CHECKING:
    from azure.cosmos._rust import _ItemFeedCursor


def normalize_feed_range(feed: Any) -> list[str]:
    """Check a feed range and return its bounds, with min included and max excluded.

    A single-point range, where min equals max and both ends are included, is
    turned into the matching range that excludes max.

    :param Any feed: A feed-range dictionary with a "Range" entry.
    :return: The minimum (included) and maximum (excluded) bounds.
    :rtype: list[str]
    :raises TypeError: The feed range or its "Range" entry is not a dictionary, its bounds are not
        strings, or its inclusion flags are not Booleans.
    :raises ValueError: The range or its bounds are missing, the range is empty, its ends are not
        included or excluded as expected, or a single-point range is not hexadecimal.
    """
    if not isinstance(feed, dict):
        raise TypeError("feed_range must be a feed-range dictionary returned by the SDK.")
    if "Range" not in feed:
        raise ValueError("feed_range requires a nonempty min-inclusive, max-exclusive Range.")
    interval = feed["Range"]
    if not isinstance(interval, dict):
        raise TypeError("feed_range 'Range' must be a dictionary.")
    if "min" not in interval or "max" not in interval:
        raise ValueError("feed_range Range must contain min and max bounds.")
    if not isinstance(interval["min"], str) or not isinstance(interval["max"], str):
        raise TypeError("feed_range Range bounds must be strings.")
    if any(not isinstance(interval.get(key, False), bool) for key in ("isMinInclusive", "isMaxInclusive")):
        raise TypeError("feed_range Range inclusion flags must be Booleans.")
    if interval.get("isMinInclusive", True) is not True:
        raise ValueError("feed_range requires a nonempty min-inclusive, max-exclusive Range.")
    if interval["min"] == interval["max"] and interval.get("isMaxInclusive", False) is True:
        if any(char not in "0123456789abcdefABCDEF" for char in interval["min"]):
            raise ValueError("feed_range point bounds must be hexadecimal.")
        interval = Range(interval["min"], interval["max"], True, True).to_normalized_range().to_dict()
    if interval["min"] >= interval["max"] or interval.get("isMaxInclusive", False) is not False:
        raise ValueError("feed_range requires a nonempty min-inclusive, max-exclusive Range.")
    return [interval["min"], interval["max"]]


def drop_unset_feed_options(options: Mapping[str, Any], operation: str) -> dict[str, Any]:
    """Return a copy of the feed options without the ones that mean "not set".

    ``retry_write`` set to None, and ``availabilityStrategy`` set to None or
    False on feeds other than ``query_items``, are treated as not given.

    :param Mapping[str, Any] options: Feed options, using their internal names.
    :param str operation: The feed operation name, for example "query_items".
    :return: The options without the unset ones.
    :rtype: dict[str, Any]
    """
    options = dict(options)
    if "retry_write" in options and options["retry_write"] is None:
        del options["retry_write"]
    strategy = options.get("availabilityStrategy", True)
    if operation != "query_items" and (strategy is None or strategy is False):
        del options["availabilityStrategy"]
    return options


class FeedConfig:
    """Check the options of one feed call and build the request for each page.

    :param Any proxy: The container proxy the feed reads from.
    :param dict[str, Any] kwargs: The caller's keywords; options are removed as they are read.
    :keyword str operation: The feed operation name, for example "query_items".
    :keyword Any adapter: The adapter that fetches pages.
    """

    def __init__(
        self, proxy: Any, kwargs: dict[str, Any], *, operation: str, adapter: Any
    ) -> None:
        self.operation = operation
        if operation != "query_items" and "populate_query_metrics" in kwargs:
            raise TypeError(f"{operation}() does not accept 'populate_query_metrics'.")
        self.hook = kwargs.pop("response_hook", None)
        if self.hook is not None and not callable(self.hook):
            raise TypeError(f"{operation} response_hook must be callable or None.")
        kwargs["request_options"] = deepcopy(kwargs.get("request_options", kwargs.pop("feed_options", {})) or {})
        self.options = drop_unset_feed_options(deepcopy(compose_options_from_kwargs(kwargs)), operation)
        if "timeout" in kwargs:
            self.options["timeout"] = kwargs.pop("timeout")
        self.timeout = self.options.get("timeout")
        validate_operation_timeout(self.timeout, operation)
        count = self.options.get("maxItemCount")
        if count is not None and (isinstance(count, bool) or not isinstance(count, int)):
            raise TypeError(f"{operation} max_item_count must be an integer or None.")
        if count is not None and (count == 0 or count < -1):
            raise ValueError(f"{operation} max_item_count must be a positive integer, -1, or None.")
        if count is not None and count > 4_294_967_295:
            raise ValueError(f"{operation} max_item_count cannot exceed 4294967295.")
        supports_cache_staleness = operation in ("query_items", "read_all_items")
        if not supports_cache_staleness and "maxIntegratedCacheStaleness" in self.options:
            raise TypeError(
                f"{operation}() does not accept max_integrated_cache_staleness_in_ms "
                "(maxIntegratedCacheStaleness); omit this option."
            )
        cache = self.options.get("maxIntegratedCacheStaleness")
        if cache is not None and (isinstance(cache, bool) or not isinstance(cache, int)):
            raise TypeError(f"{operation} cache staleness must be an integer or None.")
        if cache is not None and cache < 0:
            raise ValueError(f"{operation} cache staleness must be a nonnegative integer or None.")
        if operation != "query_items" and "populateQueryMetrics" in self.options:
            raise TypeError(f"{operation}() does not accept query metrics.")
        self.proxy = proxy
        context = proxy._client_context
        self._client_context = context
        self.response_state = context.response_state if context is not None else None
        self.adapter = adapter
        self.recording_options = RecordingOptions.take(kwargs)
        self._validate_options(kwargs, supports_cache_staleness)
        if context is not None:
            context.defaults.apply_to_options(self.options)
        self.kwargs = kwargs

    def _validate_options(self, kwargs: dict[str, Any], supports_cache_staleness: bool) -> None:
        """Reject the options and initial headers this feed does not support.

        :param dict[str, Any] kwargs: The keywords left after the options were read.
        :param bool supports_cache_staleness: Whether this feed accepts max_integrated_cache_staleness_in_ms.
        :return: None.
        :rtype: None
        :raises TypeError: An option has the wrong type, or this feed does not accept the option or header.
        """
        self._validate_option_mapping(kwargs, self.options, supports_cache_staleness)

    def _validate_option_mapping(
        self, kwargs: dict[str, Any], options: Mapping[str, Any], supports_cache_staleness: bool
    ) -> None:
        operation = self.operation
        if operation in ("read_all_items", "query_items_change_feed") and "availabilityStrategy" in options:
            raise TypeError(
                f"{operation}() does not accept availability_strategy (availabilityStrategy); omit this option."
            )
        allowed = {
            "maxItemCount", "sessionToken", "initialHeaders", "priorityLevel", "throughputBucket",
            "excludedLocations", "timeout", "continuation", "read_consistency_strategy", "utf8DecodingMode",
        }
        if supports_cache_staleness:
            allowed.add("maxIntegratedCacheStaleness")
        if operation == "query_items":
            allowed |= {
                "populateQueryMetrics", "populateIndexMetrics", "populateQueryAdvice", "enableScanInQuery",
                "availabilityStrategy", "correlatedActivityId", "responseContinuationTokenLimitInKb",
            }
        initial = options.get("initialHeaders")
        if initial is not None and not isinstance(initial, dict):
            raise TypeError(f"{operation} initial_headers must be a dict or None.")
        if any(not isinstance(name, str) for name in (initial or {})):
            raise TypeError(f"{operation} initial_headers names must be strings.")
        reserved = {
            "x-ms-continuation", "x-ms-documentdb-partitionkey", "x-ms-documentdb-partitionkeyrangeid",
            "x-ms-documentdb-query-enablecrosspartition", "x-ms-documentdb-isquery",
            "x-ms-cosmos-is-query-plan-request",
        }
        if operation == "read_all_items":
            reserved |= {"if-match", "if-none-match"} | {
                header for key, header in OPTION_HEADER_NAMES.items()
                if key not in allowed and key != "contentType"
            }
        reject_unknown_feed_kwargs(operation, kwargs)
        unsupported = [repr(name) for name in kwargs]
        unsupported.extend(f"request_options[{name!r}]" for name in options.keys() - allowed)
        if operation != "query_items_change_feed":
            unsupported.extend(
                f"initial_headers[{name!r}]" for name in (initial or {}) if name.lower() in reserved
            )
        if unsupported:
            raise TypeError(f"{operation} does not support these options: {', '.join(sorted(unsupported))}.")

    def deadline(self) -> Optional[float]:
        """Return the time (monotonic clock) by which one page fetch must finish.

        :return: The deadline, or None when the call has no timeout.
        :rtype: float or None
        """
        return None if self.timeout is None else time.monotonic() + self.timeout

    def prepared(
        self,
        token: Optional[str],
        cursor: Optional[_ItemFeedCursor],
        deadline: Optional[float],
    ) -> PreparedPageRequest:
        """Build the request for one page.

        The cursor travels with the request but is not part of the request body.

        :param str or None token: The continuation token for the next page, or None.
        :param _ItemFeedCursor or None cursor: The cursor created by this page iterator; it is required.
        :param float or None deadline: The time (monotonic clock) by which the page fetch must finish.
        :return: The request for the page.
        :rtype: ~azure.cosmos._backend.contracts.PreparedPageRequest
        :raises RuntimeError: No cursor was given.
        """
        if cursor is None:
            raise RuntimeError("The SDK could not prepare the page request because paging information was missing.")
        options = dict(self.options)
        options.pop("continuation", None)
        options.pop("maxItemCount", None)
        headers, settings = build_request_headers_and_settings(options)
        # The container lookup, query planning and the page request share the remaining time.
        remaining = remaining_timeout(deadline)
        if remaining is not None:
            settings = replace(settings, timeout_seconds=remaining)
        return PreparedPageRequest(
            op=self.operation,
            container_link=self.proxy.container_link,
            partition_key=BindingPartitionKey("cross_partition"),
            continuation=token,
            max_item_count=self.options.get("maxItemCount"),
            headers=headers,
            settings=settings,
            cursor=cursor,
        )


class ClientFeedConfig(FeedConfig):
    """FeedConfig for query_items and read_all_items, using the client's settings.

    Before the shared checks, it rejects removed and unsupported keywords and
    applies the client's default timeout.
    """

    def __init__(self, proxy: Any, kwargs: dict[str, Any], *, operation: str) -> None:
        reject_removed_options(kwargs)
        context = proxy._client_context
        if context is None:
            message = f"{operation} requires a container client created from a CosmosClient."
            raise RuntimeError(message)
        context.defaults.apply_timeout(kwargs)
        reject_unsupported_arguments(kwargs)
        super().__init__(proxy, kwargs, operation=operation, adapter=context.adapter)


class _FeedResponseState:
    """Collect the response headers of one page fetch and keep the latest response body."""

    def __init__(self) -> None:
        self.captured = CaseInsensitiveDict()
        self.envelope: dict[str, Any] = {}
        self.accumulated = ResponseHeaderAccumulator()
        self.responses = 0
        self.has_charge = False

    def capture(self, headers: Any, body: Any) -> None:
        self.responses += 1
        self.has_charge = self.has_charge or "x-ms-request-charge" in CaseInsensitiveDict(headers)
        self.accumulated(headers, None)
        self.captured.clear()
        self.captured.update(headers)
        if isinstance(body, Mapping):
            self.envelope = dict(body)


class FeedPageState(_FeedResponseState):
    """Keep one page iterator's progress and the responses of its current fetch."""

    # Each feed sets these two values for acquire_fetch_lock.
    PAGER_NAME = "feed"
    FAILED_MESSAGE = "feed pager failed."

    def __init__(self, config: FeedConfig, headers: CaseInsensitiveDict, token: Optional[str]) -> None:
        self.config = config
        self.headers = headers
        self.token = token
        self.cursor: Optional[_ItemFeedCursor] = None
        self.failed = False
        self.done = False
        super().__init__()
        self.lock = threading.Lock()

    def acquire_fetch_lock(self) -> None:
        """Take this pager's lock for one fetch.

        :return: None.
        :rtype: None
        :raises RuntimeError: An earlier fetch failed, or another fetch is using this pager now.
        """
        if self.failed:
            raise RuntimeError(self.FAILED_MESSAGE)
        # Fail at once instead of waiting. The iterator releases the lock in its finally block.
        if not self.lock.acquire(blocking=False):  # pylint: disable=consider-using-with
            raise RuntimeError(f"Concurrent use of a {self.PAGER_NAME} pager is not supported.")

    def begin(self) -> None:
        """Create the cursor on the first fetch, and reset the response totals for this fetch.

        :return: None.
        :rtype: None
        :raises RuntimeError: The installed package lacks a component needed to read item pages.
        """
        if self.cursor is None:
            cursor = self.config.adapter.create_item_feed_cursor()
            if not hasattr(cursor, "can_retry_setup"):
                raise RuntimeError(
                    "The installed azure-cosmos package is missing a component needed to read item pages. "
                    "Reinstall the package and try again."
                )
            self.cursor = cursor
        self.accumulated = ResponseHeaderAccumulator()
        self.responses = 0
        self.has_charge = False

    def invalidate(self, error: BaseException) -> None:
        """Mark this pager failed after a fetch raised, unless the fetch can be tried again.

        :param BaseException error: The error the fetch raised.
        :return: None.
        :rtype: None
        """
        # The pager stays usable only when azure.cosmos._rust reports that the failed
        # fetch never started. A timeout or cancellation always makes it unusable.
        if (
            isinstance(error, AzureError)
            and not isinstance(error, CosmosClientTimeoutError)
            and self.cursor is not None
            and self.cursor.can_retry_setup
        ):
            return
        self.failed = True
        self.cursor = None

    def parse(self, page: BackendPage) -> list[dict[str, Any]]:
        """Turn one page into rows, record its response and save its continuation token.

        :param BackendPage page: The page response to parse.
        :return: The rows of the page.
        :rtype: list[dict[str, Any]]
        :raises ValueError: The page has no valid Documents list.
        """
        result = process_backend_response(
            page_to_backend_response(page),
            response_state=(self.config.response_state if page.headers or page.continuation is not None else None),
        )
        if not isinstance(result, dict) or not isinstance(result.get("Documents"), list):
            raise ValueError(f"{self.config.operation} received an invalid Documents response envelope.")
        rows = result["Documents"]
        if self.config.operation != "query_items" and any(not isinstance(row, dict) for row in rows):
            raise ValueError("read_all_items received a non-object document.")
        # The cursor can finish without another service backend response.
        # In that case, do not add a hook call or a request charge.
        if rows or page.continuation is not None or page.headers:
            self.capture(result.get_response_headers(), result)
        self.token = page.continuation
        if self.token is None:
            self.captured.pop("x-ms-continuation", None)
        else:
            self.captured["x-ms-continuation"] = self.token
        return rows

    def notify_response(self, headers: Mapping[str, Any], body: Mapping[str, Any]) -> None:
        """Call the response hook, if any, with copies of the headers and body.

        :param headers: The response headers to pass to the hook.
        :type headers: Mapping[str, Any]
        :param body: The response body to pass to the hook.
        :type body: Mapping[str, Any]
        :return: None.
        :rtype: None
        :raises RuntimeError: The hook raised StopIteration or StopAsyncIteration.
        """
        hook = self.config.hook
        if hook is not None:
            try:
                call_response_hook(
                    hook,
                    CaseInsensitiveDict(deepcopy(headers)),
                    CosmosDict(deepcopy(body), response_headers=CaseInsensitiveDict(deepcopy(headers))),
                )
            except (StopIteration, StopAsyncIteration) as error:
                raise RuntimeError(
                    f"{self.config.operation} response_hook raised an iteration-stop exception."
                ) from error

    def finish(
        self, rows: list[dict[str, Any]], deadline: Optional[float], *, notify_hook: bool = True
    ) -> tuple[Optional[str], list[dict[str, Any]]]:
        """Publish the headers of this fetch and, if asked, call the response hook.

        :param list[dict[str, Any]] rows: The rows being delivered.
        :param float or None deadline: The time (monotonic clock) by which the fetch must finish.
        :keyword bool notify_hook: Whether to call the response hook here.
        :return: The continuation token and the rows.
        :rtype: tuple[str or None, list[dict[str, Any]]]
        """
        remaining_timeout(deadline)
        headers = CaseInsensitiveDict(self.accumulated.headers if self.responses else self.headers)
        if self.responses and not self.has_charge:
            headers.pop("x-ms-request-charge", None)
        if self.token is None:
            headers.pop("x-ms-continuation", None)
        else:
            headers["x-ms-continuation"] = self.token
        if notify_hook and self.responses and self.config.hook is not None:
            body = dict(self.envelope)
            body["Documents"] = rows
            if "_count" in body:
                body["_count"] = len(rows)
            self.notify_response(headers, body)
        self.headers.clear()
        self.headers.update(headers)
        self.done = self.is_done()
        if self.done:
            self.cursor = None
        return self.token, rows

    def is_done(self) -> bool:
        return self.token is None
