# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Page through database and container listings. Each iterator tracks its own continuation."""

from __future__ import annotations

import threading
import time
from typing import Any, Callable, Optional, Protocol

from azure.core.paging import PageIterator
from azure.core.utils import CaseInsensitiveDict

from .._backend.contracts import BackendPage, PreparedPageRequest
from .._backend.errors import BindingProtocolError
from .._operation_deadline import remaining_timeout
from .._telemetry import RecordingOptions, trace_operation
from ._response_parse import page_to_backend_response, process_backend_response


class MetadataFeedConfig(Protocol):
    """Settings and page builders required by the database and container pagers.

    ``response_key`` identifies the list of rows in each response. A missing
    ``telemetry_owner`` disables tracing. ``legacy_page`` supplies the page only
    when the pager does not use a prepared request.
    """

    operation: str
    response_key: str
    owner_name: str
    options: dict[str, Any]
    kwargs: dict[str, Any]
    recording_options: RecordingOptions
    hook: Optional[Callable[..., Any]]
    backend: Any
    response_state: Any
    telemetry_owner: Any
    rust: bool

    @property
    def query_payload(self) -> Optional[dict[str, Any]]: ...

    @property
    def binding_operation(self) -> str: ...

    def deadline(self) -> Optional[float]: ...

    def prepared(self, token: Optional[str], deadline: Optional[float]) -> PreparedPageRequest: ...

    def legacy_page(
        self,
        token: Optional[str],
        deadline: Optional[float],
        response_headers: Optional[CaseInsensitiveDict] = None,
    ) -> Any: ...


class MetadataFeedTiming:
    """Work out the time limit for each page of a listing.

    When the timeout applies to the whole operation, every page shares one
    end time that starts when the listing is created. Otherwise each page gets
    the full timeout, counted from when that page starts.

    :param float or None timeout: Validated timeout in seconds, or None for no limit.
    :param bool whole_operation: Whether the timeout covers the whole listing.
    :param float started: Monotonic time before the listing options were prepared.
    """

    def __init__(self, timeout: Optional[float], whole_operation: bool, started: float) -> None:
        self.timeout = timeout
        self.operation_deadline = (
            started + timeout if timeout is not None and whole_operation else None
        )

    def deadline(self) -> Optional[float]:
        """Return the end time for the page that is about to be fetched.

        :return: A time.monotonic() value, or None when there is no time limit.
        :rtype: float or None
        """
        if self.operation_deadline is not None:
            return self.operation_deadline
        return None if self.timeout is None else time.monotonic() + self.timeout


class MetadataFeedPageState:
    """The state of one listing pager.

    It holds the continuation token for the next page, whether the listing is
    finished, and whether an earlier fetch failed. A pager that failed cannot
    be used again, and two fetches on one pager cannot run at the same time.

    :param MetadataFeedConfig config: The listing that builds each page request.
    :param str or None token: Continuation token to start from, or None to start at the beginning.
    """

    def __init__(self, config: MetadataFeedConfig, token: Optional[str]) -> None:
        self.config = config
        self.token = token if token is not None else config.options.get("continuation")
        self.failed = False
        self.done = False
        self.lock = threading.Lock()

    def parse(self, page: BackendPage) -> tuple[list[Any], CaseInsensitiveDict]:
        """Read the rows and response headers from one page.

        :param BackendPage page: The page response to parse.
        :return: The rows and the response headers.
        :rtype: tuple[list[Any], CaseInsensitiveDict]
        :raises BindingProtocolError: The rows are missing or are not a list of dicts.
        """
        result = process_backend_response(
            page_to_backend_response(page),
            response_state=self.config.response_state,
        )
        rows = result.get(self.config.response_key)
        if not isinstance(rows, list) or (
            self.config.query_payload is None and any(not isinstance(row, dict) for row in rows)
        ):
            raise BindingProtocolError(
                f"{self.config.operation} received an invalid {self.config.response_key} response."
            )
        return rows, CaseInsensitiveDict(result.get_response_headers())

    def accept(
        self,
        response: tuple[list[Any], Any],
        deadline: Optional[float],
    ) -> list[Any]:
        """Save the next continuation token, call the response hook and return the rows.

        :param tuple response: The rows and response headers of one page.
        :param float or None deadline: End time for this page.
        :return: The rows of the page.
        :rtype: list[Any]
        :raises RuntimeError: The response hook raised StopIteration or StopAsyncIteration.
        :raises BindingProtocolError: The page was empty, not the last one, and did not move
            the continuation token forward.
        """
        rows, headers = response
        remaining_timeout(deadline)
        previous = self.token
        self.token = headers.get("x-ms-continuation") or None
        self.done = self.token is None
        if self.config.hook is not None:
            try:
                self.config.hook(CaseInsensitiveDict(headers))
            except (StopIteration, StopAsyncIteration) as error:
                raise RuntimeError(
                    f"{self.config.operation} response_hook raised an iteration-stop exception."
                ) from error
        if not rows and not self.done and self.token == previous:
            raise BindingProtocolError(f"{self.config.operation} returned an empty page without continuation progress.")
        return rows

    def acquire(self) -> None:
        """Take the pager's lock before a fetch. The caller releases it afterwards.

        :raises RuntimeError: Another fetch is running on this pager, or an earlier fetch failed.
        """
        if not self.lock.acquire(blocking=False):  # pylint: disable=consider-using-with
            raise RuntimeError(f"Concurrent use of a {self.config.operation} pager is not supported.")
        if self.failed:
            self.lock.release()
            operation = self.config.operation
            raise RuntimeError(
                f"{operation} pager failed; start a new {operation} pager from the last delivered continuation token."
            )


class MetadataFeedPageIterator(PageIterator):
    """Return the pages of a database or container listing.

    :param MetadataFeedConfig config: The listing that builds each page request.
    :param str continuation_token: Optional continuation token from an earlier page.
    """

    def __init__(self, config: MetadataFeedConfig, continuation_token: Optional[str] = None) -> None:
        self.state = MetadataFeedPageState(config, continuation_token)
        super().__init__(self._fetch, lambda value: value, continuation_token=self.state.token)

    def __next__(self) -> Any:
        self.state.acquire()
        try:
            return super().__next__()
        except StopIteration:
            raise
        except BaseException:
            self.state.failed = True
            raise
        finally:
            self.state.lock.release()

    next = __next__

    def _fetch(self, _token: Optional[str]) -> Any:
        """Fetch pages until one has rows or the listing ends.

        Empty pages are skipped. When the timeout covers the whole operation,
        all the skipped pages share the same time limit.

        :param str _token: Unused; the page state keeps the continuation token.
        :return: The next continuation token and the rows.
        :rtype: tuple
        """
        state = self.state
        if state.done:
            raise StopIteration
        deadline = state.config.deadline()

        def fetch(_owner: Any, **_tracing_kwargs: Any) -> list[Any]:
            remaining_timeout(deadline)
            if state.config.rust:
                pages = state.config.backend.execute_pages(
                    state.config.prepared(state.token, deadline),
                    deadline=deadline,
                )
                try:
                    page = next(pages)
                except StopIteration as error:
                    raise BindingProtocolError("No page was returned for this request.") from error
                finally:
                    pages.close()
                response = state.parse(page)
            else:
                response = state.config.legacy_page(state.token, deadline)
            return state.accept(response, deadline)

        if state.config.telemetry_owner is not None:
            fetch = trace_operation(
                binding_operation=state.config.binding_operation,
                operation_name=state.config.operation,
                name_of_span=f"{state.config.owner_name}.{state.config.operation}.fetch",
            )(fetch)
        while True:
            rows = fetch(state.config.telemetry_owner, **state.config.recording_options.kwargs)
            if rows:
                return state.token, rows
            if state.done:
                self.continuation_token = None
                raise StopIteration
