# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Send item reads and writes for both the synchronous and asynchronous clients."""
from __future__ import annotations

import asyncio  # pylint: disable=do-not-import-asyncio
from collections.abc import Mapping
from concurrent.futures import Future, TimeoutError as FutureTimeoutError
from contextlib import contextmanager
from dataclasses import replace
from importlib import import_module
import json
import logging
import os
from pathlib import Path
from threading import Lock, Thread
import time
from types import SimpleNamespace
from weakref import WeakValueDictionary

from azure.core.exceptions import DecodeError, ODataV4Format, ServiceRequestError, ServiceResponseError
from azure.core.utils import CaseInsensitiveDict

from .._constants import _Constants
from .._cosmos_responses import CosmosDict, CosmosList
from .._diagnostic_logging import (
    capture_log_diagnostics, discard_attached_diagnostics, record_response, record_transport_failure
)
from ..exceptions import (
    CosmosAccessConditionFailedError, CosmosClientTimeoutError, CosmosHttpResponseError,
    CosmosResourceExistsError, CosmosResourceNotFoundError,
)
from ..partition_key import NonePartitionKeyValue
from ._async_credential_bridge import AsyncTokenCredentialBridge
from ._batch import check_batch_results, prepare_batch
from .credentials import is_async_credential
from ._item_request import (
    HEADERS_SET_PER_REQUEST, PreparedRead, binding_partition_key, item_settings, operation_timeout,
    normalized_key, resolve_item_target,
)
from ._read_many import ReadManyRequest
from ._write_request import DELETE_ALL, prepare_write
from .errors import UnsupportedAggregateQueryFormat, UnsupportedQueryError, raise_if_fan_out_exceeded
from .read_consistency import validate_read_consistency_strategy
from .request_settings import binding_settings_contract_error

_LOGGER = logging.getLogger(__name__)

_QUERY_PLAN_INTEROP_DIRECTORY_ENV = "AZURE_COSMOS_QUERYPLANINTEROP_DIR"
_QUERY_PLAN_INTEROP_CONFIG_LOCK = Lock()


def configure_packaged_query_plan_interop(extension_module):
    """Use the packaged query-planning library when no directory is configured.

    Leave AZURE_COSMOS_QUERYPLANINTEROP_DIR unchanged if set. If the package has no library
    directory, let the extension locate the library.

    :param extension_module: The azure.cosmos._rust module, or None when it is not installed.
    :type extension_module: typing.Any
    """
    if extension_module is None:
        return
    module_file = getattr(extension_module, "__file__", None)
    if not module_file or _QUERY_PLAN_INTEROP_DIRECTORY_ENV in os.environ:
        return

    try:
        package_directory = Path(module_file).resolve().parent / ".libs"
        if package_directory.is_dir():
            with _QUERY_PLAN_INTEROP_CONFIG_LOCK:
                os.environ.setdefault(_QUERY_PLAN_INTEROP_DIRECTORY_ENV, str(package_directory))
    except OSError:
        _LOGGER.warning(
            "The SDK could not configure local query planning. Queries may need to request a plan from the service.",
            exc_info=True,
        )


def _remaining(deadline):
    if deadline is None:
        return None
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise CosmosClientTimeoutError()
    return seconds


def _wait_for_handle(future, deadline):
    if future.done():
        return future.result(0)
    # Wait on a plain lock so Ctrl+C can interrupt the wait.
    # The setup callback releases the lock. A with block can't time out while acquiring it.
    ready = Lock()
    ready.acquire()  # pylint: disable=consider-using-with
    future.add_done_callback(lambda _: ready.release())
    while not future.done():
        remaining = None if deadline is None else deadline - time.monotonic()
        if remaining is not None and remaining <= 0:
            break
        # Short waits let Python handle Ctrl+C on Windows as well as POSIX.
        interval = 0.1 if remaining is None else min(remaining, 0.1)
        if ready.acquire(timeout=interval):  # pylint: disable=consider-using-with
            break
    return future.result(0)


_PARTITIONLESS_DELETE = (
    "NonePartitionKeyValue is not supported. This SDK does not support partitionless containers "
    "(containers created without a partition key)."
)


def _deletes_missing_key(op, kwargs):
    return op == DELETE_ALL and kwargs.get("partition_key") is NonePartitionKeyValue


def _container_read_options(prepared, deadline):
    """Options for reading the container's properties within the delete's time limit and excluded regions.

    :param prepared: The prepared delete request.
    :type prepared: ~azure.cosmos._backend._write_request.PreparedWrite
    :param deadline: The delete's deadline, or None when it has no time limit.
    :type deadline: float or None
    :return: Keyword arguments for the container's properties lookup.
    :rtype: dict
    """
    options = {"_resource_deadline": deadline, "timeout": prepared.settings.timeout_seconds}
    if prepared.settings.excluded_locations is not None:
        options["excluded_locations"] = list(prepared.settings.excluded_locations)
    return options


def _reject_partitionless_container(properties):
    # NonePartitionKeyValue on a container created without a partition key would need an empty key,
    # which this SDK does not send.
    if properties["partitionKey"].get("systemKey", False):
        raise ValueError(_PARTITIONLESS_DELETE)


class _RequestEntityTooLargeFormat(ODataV4Format):
    """Some 413 responses carry a list of messages but omit the service error code.

    :param value: The error body returned by the service.
    :type value: Any
    """

    def __init__(self, value):
        if isinstance(value, Mapping) and "error" not in value and not value.get("code"):
            errors = value.get("Errors")
            if isinstance(errors, list) and errors and all(isinstance(entry, str) for entry in errors):
                value = {**value, "code": "RequestEntityTooLarge", "message": value.get("message") or "\n".join(errors)}
        super().__init__(value)


class _Response:
    def __init__(self, raw, *, patch=False, cursor_page=False):
        self.patch_tracking_id = None
        if patch and isinstance(raw, tuple) and len(raw) == 6:
            raw, self.patch_tracking_id = raw[:5], raw[5]
        if not isinstance(raw, tuple) or len(raw) != 5:
            raise RuntimeError("The item operation response has an unexpected format.")
        self.status_code, self.sub_status, headers, body, diagnostics = raw
        self._body = bytes(body or b"")
        self.headers = CaseInsensitiveDict(headers or {})
        self.reason = ""
        count = diagnostics[0] if isinstance(diagnostics, tuple) else None
        self.request_count = count
        self.request_charge = self.headers.get("x-ms-request-charge")
        # An exhausted cursor can return an empty envelope without a service request.
        if not cursor_page or self.headers or count is not None or self.status_code != 200:
            snapshot = diagnostics[2] if isinstance(diagnostics, tuple) and len(diagnostics) > 2 else None
            received = diagnostics[3] if isinstance(diagnostics, tuple) and len(diagnostics) > 3 else None
            diagnostic_headers = self.headers
            if isinstance(diagnostics, tuple) and len(diagnostics) > 4:
                # Offer diagnostics cover every page, but the headers describe only the final page.
                self.request_charge = diagnostics[4]
                diagnostic_headers = self.headers.copy()
                diagnostic_headers["x-ms-request-charge"] = self.request_charge
            charge_override = record_response(
                self.status_code, self.sub_status, diagnostic_headers, count, snapshot, received
            )
            # Throughput pollers accumulate the same retry-inclusive charge across separate operations.
            if charge_override is not None:
                self.request_charge = str(charge_override)
        charge = self.headers.get("x-ms-request-charge")
        if charge is not None and not isinstance(charge, str):
            self.headers["x-ms-request-charge"] = str(float(charge))

    def text(self, encoding=None):
        return self._body.decode(encoding or "utf-8", errors="replace")

    def body(self):
        return self._body

    def json(self):
        try:
            # The driver already replaces invalid bytes when the effective mode is Lossy.
            data = self._body.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise DecodeError(
                message=f"Failed to decode response body as UTF-8: {exc.reason}. "
                        "Set utf8_decoding_mode='Lossy' to replace invalid bytes.",
                response=self, error=exc,
            ) from exc
        try:
            return json.loads(data)
        except (ValueError, RecursionError) as exc:
            raise DecodeError(message=f"Failed to decode JSON data: {exc}", response=self, error=exc) from exc

    def error(self, *, query=False):
        cls = {404: CosmosResourceNotFoundError, 409: CosmosResourceExistsError,
               412: CosmosAccessConditionFailedError}.get(self.status_code, CosmosHttpResponseError)
        kwargs = {"error_format": _RequestEntityTooLargeFormat} if self.status_code == 413 else {}
        if query and self.status_code == 400 and self.headers.get("x-ms-substatus", self.sub_status) in (1004, "1004"):
            kwargs["error_format"] = UnsupportedAggregateQueryFormat
        error = cls(status_code=self.status_code, sub_status=self.sub_status or None,
                    response=self, message=self.text(), **kwargs)
        error.patch_tracking_id = self.patch_tracking_id
        return error


def _timeout_error(exc, attributes):
    # type() is used on purpose: isinstance() would also accept True and False as int.
    # pylint: disable=unidiomatic-typecheck,too-many-boolean-expressions
    if "_cosmos_timeout_throttle_status" not in attributes:
        return CosmosClientTimeoutError(error=exc)
    status = attributes["_cosmos_timeout_throttle_status"]
    if (type(status) is not tuple or len(status) != 2 or type(status[0]) is not int or status[0] != 429
            or type(status[1]) is not int or not 0 <= status[1] < 2**32):
        raise RuntimeError("The item operation timeout included invalid throttling information.") from exc
    throttle = CosmosHttpResponseError(
        status_code=429, sub_status=status[1] or None,
        message="The last completed request before the operation timeout returned HTTP 429; "
                "response details are unavailable.",
    )
    return CosmosClientTimeoutError(error=throttle)


class OperationContext:
    """Name the operation that a response belongs to.

    :param str operation: The operation's name, such as ``read_item``.
    """

    def __init__(self, operation="read_item"):
        self.operation = operation
        self.batch_size = None

    def record(self, response):
        """Keep details from a response. Item operations keep nothing here; subclasses can.

        :param response: The response returned for the operation.
        :type response: Any
        """


def _record_credential_failure(attributes):
    # The exception belongs to the credential, which may raise the same object again. Remove what an
    # earlier operation left on it, and the values below so they can't be counted for a later operation.
    # The throughput code reads and removes the offer values.
    discard_attached_diagnostics(attributes)
    count = attributes.pop("_cosmos_request_count", None)
    snapshot = attributes.pop("_cosmos_log_diagnostics", None)
    if count is not None:
        record_transport_failure(count, snapshot, attributes.get("_cosmos_offer_metrics"))


@contextmanager
def _map_errors(extension, deadline, context):
    try:
        yield
    except extension._DriverTransportError as exc:  # pylint: disable=protected-access
        record_transport_failure(
            getattr(exc, "_cosmos_request_count", None), getattr(exc, "_cosmos_log_diagnostics", None),
            getattr(exc, "_cosmos_offer_metrics", None),
        )
        cls = ServiceRequestError if getattr(exc, "_cosmos_request_not_sent", False) is True else ServiceResponseError
        error = cls(message=str(exc))
        if context.operation == "patch_item":
            error.patch_tracking_id = getattr(exc, "patch_tracking_id", None)
        raise error from exc
    except extension._DriverResponseError as exc:  # pylint: disable=protected-access
        if len(exc.args) != 1:
            raise RuntimeError("The item operation error response has an unexpected format.") from exc
        response = _Response(exc.args[0])
        context.record(response)
        # An absent partitionKey can fail container resolution before the binding
        # sees the key paths. Other malformed metadata can produce the same error.
        if (response.status_code, response.sub_status) == (500, 20020) and not response.body() and (
            context.operation in (
                "read_item", "create_item", "upsert_item", "replace_item", "patch_item", "delete_item"
            )
        ):
            raise CosmosHttpResponseError(
                status_code=response.status_code, sub_status=response.sub_status, response=response,
                message="Could not decode container metadata. This SDK does not support partitionless containers "
                        "(containers created without a partition key).",
            ) from exc
        raise response.error(query=context.operation == "query_items") from exc
    except (TimeoutError, asyncio.TimeoutError, FutureTimeoutError) as exc:
        attributes = BaseException.__dict__["__dict__"].__get__(exc)
        if attributes.get("_cosmos_credential_error") is True:
            _record_credential_failure(attributes)
            raise
        if deadline is None and attributes.get("_cosmos_client_operation_timeout") is not True:
            raise
        record_transport_failure(
            attributes.get("_cosmos_request_count"), attributes.get("_cosmos_log_diagnostics"),
            attributes.get("_cosmos_offer_metrics"),
        )
        error = _timeout_error(exc, attributes)
        error.patch_tracking_id = attributes.get("patch_tracking_id")
        raise error from exc
    except getattr(extension, "_UnsupportedQueryFeatureError", ()) as exc:
        if context.operation == "query_items":
            raise UnsupportedQueryError.from_driver(exc) from exc
        raise
    except Exception as exc:
        attributes = BaseException.__dict__["__dict__"].__get__(exc)
        if attributes.get("_cosmos_credential_error") is True:
            _record_credential_failure(attributes)
        raise


def _finish(raw, deadline, context):
    response = _Response(raw, patch=context.operation == "patch_item")
    context.record(response)
    headers = response.headers
    if not 200 <= response.status_code < 300 and not (
        context.operation == "read_item" and response.status_code == 304
    ):
        raise response.error()
    data = response.json() if response.body() else {}
    is_batch = context.operation == "execute_item_batch"
    if is_batch:
        check_batch_results(data, response, context.batch_size)
    deleted = context.operation in ("delete_item", "delete_all_items_by_partition_key")
    # Once the service has confirmed a write or batch, return its result even if the time limit has just passed.
    # Only a read is checked against the time limit again here.
    if context.operation == "read_item":
        _remaining(deadline)
    if is_batch:
        return CosmosList(data, response_headers=headers)
    # A delete has no body to return, so it returns an empty result that carries the response headers.
    return CosmosDict({} if deleted else data, response_headers=headers,
                      patch_tracking_id=response.patch_tracking_id)


class ItemOperationClient:
    # This is an internal helper, not a public SDK client, so the public client rules do not apply.
    # pylint: disable=client-accepts-api-version-keyword,missing-client-constructor-parameter-credential
    # pylint: disable=missing-client-constructor-parameter-kwargs,client-method-missing-type-annotations
    # pylint: disable=client-method-name-no-double-underscore,specify-parameter-names-in-call
    # pylint: disable=too-many-instance-attributes,protected-access
    def __init__(self, options, read_consistency_strategy=None, availability_strategy=None, runtime=None):
        for name in ("consistency_level", "consistencyLevel"):
            if name in options:
                raise TypeError(f"{name} has been removed; use read_consistency_strategy instead.")
        self._default_timeout = operation_timeout(options.get("timeout"))
        # None leaves hedging to the default (on). False turns it off. True or a mapping turns it on.
        self._hedging_enabled = None if availability_strategy is None else availability_strategy is not False
        self._strategy = validate_read_consistency_strategy(read_consistency_strategy)
        # The client keeps its runtime alive until it is closed.
        self._runtime = runtime
        self._config = {
            "session_capturing_disabled": options.pop("session_capturing_disabled", None),
            "user_agent_suffix": options.get("user_agent_suffix"),
            "utf8_decoding_mode": options.pop("utf8_decoding_mode", None),
            "headers": CaseInsensitiveDict(options.get("headers") or {}),
            "aad_scope_override": os.environ.get(_Constants.AAD_SCOPE_OVERRIDE) or None,
        }
        self._throttle_count = options.get("retry_throttle_total")
        self._throttle_wait = options.pop("throttle_retry_wait_threshold_seconds", None)
        # Reject unsupported settings on the first item operation rather than silently ignoring them.
        self._custom_transport = next(
            (key for key in ("transport", "connection_cert", "ssl_config", "proxies", "proxy_config")
             if options.get(key) is not None), None,
        )
        if isinstance(options.get("connection_verify"), str):
            self._custom_transport = "connection_verify"
        self._lock = Lock()
        self._metadata_locks = WeakValueDictionary()
        self._acquisition = None
        self._extension = None
        self._handle = None
        self._bridge = None
        self._closed = False

    def metadata_lock(self, link, candidate):
        """Share a lock between proxies reading the same container.

        :param str link: The container link.
        :param candidate: The proxy's lock to use if no lock exists for this link.
        :type candidate: threading.Lock or asyncio.Lock
        :return: The lock for this container.
        :rtype: threading.Lock or asyncio.Lock
        """
        with self._lock:
            return self._metadata_locks.setdefault(link, candidate)

    def _acquire(self, connection, loop):
        _rust = import_module("azure.cosmos._rust")  # Load the extension only when an item operation needs it.

        with self._lock:
            if self._closed:
                raise RuntimeError("The Cosmos client is closed.")
            if self._custom_transport:
                raise TypeError(f"Item operations cannot use the {self._custom_transport} setting.")
            if self._bridge is not None:
                self._bridge.check_owner_loop(loop)
            if self._acquisition is not None:
                return _rust, self._acquisition
            contract_error = binding_settings_contract_error(_rust)
            if contract_error:
                raise RuntimeError(contract_error)
            policy = connection.connection_policy
            credential = connection.aad_credentials
            if connection.master_key is None and credential is None:
                raise TypeError("Item operations require an account key or a token credential.")
            config = SimpleNamespace(
                # Client-wide headers are added to each request in Python, where the request options
                # can replace them. The driver keeps only the others, for the lookups it makes itself.
                **{**self._config, "headers": {
                    name: value for name, value in self._config["headers"].items()
                    if name.lower() not in HEADERS_SET_PER_REQUEST
                }}, preferred_locations=tuple(policy.PreferredLocations or ()),
                excluded_locations=tuple(policy.ExcludedLocations or ()),
                throttling_max_retry_count=(policy.RetryOptions.MaxRetryAttemptCount if self._throttle_count is None
                                            else self._throttle_count),
                throttling_max_retry_wait_time_seconds=(policy.RetryOptions.MaxWaitTimeInSeconds
                                                        if self._throttle_wait is None else self._throttle_wait),
                hedging_enabled=self._hedging_enabled,
                hedging_threshold_ms=getattr(connection.availability_strategy, "threshold_ms", None),
                read_consistency_strategy=self._strategy,
                # Initialization runs on a separate thread. Later calls must
                # read their own context, not inherit the first call's choice.
                capture_initial_diagnostics=capture_log_diagnostics(),
                capture_log_diagnostics=capture_log_diagnostics,
            )
            future = Future()
            args = (connection.url_connection, connection.master_key, config)
            runtime = None if self._runtime is None else self._runtime._handle  # pylint: disable=protected-access
            bridge = None
            if credential is not None and loop is not None and is_async_credential(credential):
                bridge = AsyncTokenCredentialBridge.acquire(credential, loop=loop)
                credential = bridge
            try:
                if credential is not None:
                    args += (credential,)
                # Account discovery can request credentials, so it must not block their event loop.
                Thread(target=self._initialize, args=(future, _rust, args, runtime), daemon=True).start()
            except BaseException:
                if bridge is not None:
                    bridge._close_cosmos_async_bridge()
                raise
            # _initialize takes this same lock before completing the shared future.
            self._extension, self._bridge, self._acquisition = _rust, bridge, future
            return _rust, future

    def _initialize(self, future, extension, args, runtime=None):
        try:
            configure_packaged_query_plan_interop(extension)
            # Without a runtime, the driver uses the shared default runtime.
            handle = (extension.acquire_driver_handle(*args) if runtime is None
                      else extension.acquire_driver_handle(*args, runtime=runtime))
            completed = Future()
            completed.set_result(handle)
            with self._lock:
                if not self._closed:
                    self._handle = handle
                    # Calls that waited for startup leave callbacks on the original future, even if
                    # they were interrupted or timed out. Replace it so the client doesn't keep them.
                    self._acquisition = completed
                    future.set_result(handle)
                    return
            extension.release_driver_handle(handle)
            raise RuntimeError("The Cosmos client is closed.")
        except BaseException as exc:  # pylint: disable=broad-exception-caught
            with self._lock:
                self._acquisition = None
                bridge, self._bridge = self._bridge, None
            if bridge is not None:
                bridge._close_cosmos_async_bridge()
            future.set_exception(exc)

    def close(self):
        with self._lock:
            self._closed = True
            self._runtime = None
            handle, self._handle = self._handle, None
            bridge, self._bridge = self._bridge, None
            self._acquisition = None
        try:
            if handle is not None:
                self._extension.release_driver_handle(handle)
        finally:
            if bridge is not None:
                bridge._close_cosmos_async_bridge()

    def __del__(self):
        try:
            self.close()
        except Exception:  # pylint: disable=broad-exception-caught
            pass  # Never raise during interpreter shutdown or failed construction.

    def refresh_recreated_container(self, container_link, rid, options):
        """Update the driver's copy of a container that was deleted and created again.

        ``container.read()`` calls this with the resource ID it just read and its
        request options. Any request this makes uses the time left in the read's
        time limit and skips the read's excluded regions. If item operations have
        not started yet, or the time is up, nothing is done.

        :param str container_link: Link to the container that was read.
        :param str rid: Resource ID from the read response.
        :param dict options: Request options from the container read.
        :return: True if the cached container was refreshed.
        :rtype: bool
        """
        args = self._refresh_args(container_link, rid, options)
        if args is None:
            return False
        return self._extension.refresh_container_if_recreated(*args)

    async def refresh_recreated_container_async(self, container_link, rid, options):
        """Refresh a cached container after a read detects that it was recreated.

        :param str container_link: Link to the container that was read.
        :param str rid: Resource ID from the read response.
        :param dict options: Request options from the container read.
        :return: True if the cached container was refreshed.
        :rtype: bool
        """
        args = self._refresh_args(container_link, rid, options)
        if args is None:
            return False
        return await self._extension.refresh_container_if_recreated_async(*args)

    def _refresh_args(self, container_link, rid, options):
        with self._lock:
            handle = self._handle
        if handle is None or not rid:
            return None
        timeout = options.get("timeout")
        if timeout is None:
            timeout = self._default_timeout
        deadline = options.get("_resource_deadline")
        remaining = None
        if deadline is not None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
        elif timeout is not None:
            started = options.get(_Constants.OperationStartTime, time.time())
            remaining = started + timeout - time.time()
            if remaining <= 0:
                return None
        excluded = options.get(_Constants.Kwargs.EXCLUDED_LOCATIONS)
        return handle, container_link, rid, remaining, None if excluded is None else list(excluded)

    def _prepare(self, container, item, kwargs):
        options = kwargs.get("request_options", kwargs.get("feed_options")) or {}
        if kwargs.get("timeout", options.get("timeout")) is None:
            kwargs["timeout"] = self._default_timeout
        connection = container.client_connection
        headers, settings, deadline = item_settings(
            kwargs, connection.default_headers, client_headers=self._config["headers"],
            client_strategy=getattr(connection, "availability_strategy", None),
        )
        item_id, link = resolve_item_target(item)
        return connection, headers, settings, deadline, item_id, link

    def read(self, container, item, partition_key, **kwargs):
        context = OperationContext()
        connection, headers, settings, deadline, item_id, link = self._prepare(container, item, kwargs)
        key = binding_partition_key(normalized_key(partition_key))
        prepared = PreparedRead(container.container_link, item_id, link, key, settings, headers)
        return self._send(connection, prepared, deadline, context)

    def _send(self, connection, prepared, deadline, context):
        raw = self._send_raw(connection, prepared, deadline, context)
        return _finish(raw, deadline, context)

    def _send_raw(self, connection, prepared, deadline, context, *, feed_state=None, **options):
        _remaining(deadline)
        extension, future = self._acquire(connection, None)
        with _map_errors(extension, deadline, context):
            cursor = feed_state.ensure_cursor(extension) if feed_state is not None else None
            handle = _wait_for_handle(future, deadline)
            if cursor is not None:
                return extension.fetch_page_with_cursor(
                    handle, prepared, cursor, timeout_seconds=_remaining(deadline)
                )
            send = getattr(extension, prepared.op)
            return send(handle, prepared, **options, timeout_seconds=_remaining(deadline))

    async def read_async(self, container, item, partition_key, **kwargs):
        context = OperationContext()
        connection, headers, settings, deadline, item_id, link = self._prepare(container, item, kwargs)
        key = binding_partition_key(normalized_key(partition_key))
        prepared = PreparedRead(container.container_link, item_id, link, key, settings, headers)
        return await self._send_async(connection, prepared, deadline, context)

    async def _send_async(self, connection, prepared, deadline, context):
        raw = await self._send_raw_async(connection, prepared, deadline, context)
        return _finish(raw, deadline, context)

    async def _send_raw_async(self, connection, prepared, deadline, context, *,
                              feed_state=None, enforce_timeout=False, **options):
        _remaining(deadline)
        extension, future = self._acquire(connection, asyncio.get_running_loop())
        with _map_errors(extension, deadline, context):
            if feed_state is not None:
                cursor = feed_state.ensure_cursor(extension)
            if future.done():
                handle = future.result()
            else:
                waiter = asyncio.wrap_future(future)
                waiter.add_done_callback(lambda done: None if done.cancelled() else done.exception())
                try:
                    await asyncio.wait_for(asyncio.shield(waiter), _remaining(deadline))
                except TimeoutError:
                    # Python 3.11 and 3.12 replace a TimeoutError from setup with a new copy, which loses
                    # the credential mark. Raise the original error from the setup future instead.
                    if waiter.done() and not waiter.cancelled() and waiter.exception() is not None:
                        future.result()
                    raise
                handle = future.result()
            remaining = _remaining(deadline)
            if feed_state is not None:
                operation = extension.fetch_page_with_cursor_async(
                    handle, prepared, cursor, timeout_seconds=remaining
                )
            else:
                send = getattr(extension, prepared.op + "_async")
                operation = send(handle, prepared, **options, timeout_seconds=remaining)
            try:
                if (enforce_timeout or feed_state is not None or prepared.op == "read_items") and remaining is not None:
                    return await asyncio.wait_for(operation, remaining)
                return await operation
            except asyncio.CancelledError:
                # An interrupted binding call supplies neither a response nor an attempt count.
                record_response(None, None, {}, None)
                raise

    def _prepare_feed_page(self, state, deadline):
        prepared, token = state.page_request()
        context = OperationContext(prepared.op)
        settings = replace(prepared.settings, timeout_seconds=_remaining(deadline),
                           query=replace(prepared.settings.query, continuation=token))
        return replace(prepared, settings=settings), context

    def fetch_feed_page(self, state, deadline):
        prepared, context = self._prepare_feed_page(state, deadline)
        raw = self._send_raw(state.config.connection, prepared, deadline, context, feed_state=state)
        return self._feed_response(raw, context, state)

    async def fetch_feed_page_async(self, state, deadline):
        prepared, context = self._prepare_feed_page(state, deadline)
        raw = await self._send_raw_async(state.config.connection, prepared, deadline, context, feed_state=state)
        return self._feed_response(raw, context, state)

    @staticmethod
    def _feed_response(raw, context, state):
        # Only an exhausted cursor can finish without a service response.
        response = _Response(raw, cursor_page=not state.cursor.has_more)
        context.record(response)
        if not state.accepts(response.status_code):
            raise_if_fan_out_exceeded(context.operation, response)
            raise response.error(query=state.is_query)
        return response

    @staticmethod
    def _consume_read_page(request, context, result):
        cursor, raw = result
        if raw is not None:
            response = _Response(raw)
            context.record(response)
            request.consume(response)
        return cursor

    def read_many(self, container, items, **kwargs):
        context = OperationContext("read_items")
        request = ReadManyRequest(container, items, kwargs, self._default_timeout, self._config["headers"])
        cursor = None
        more = bool(request.prepared.read_many_items)
        while more:
            result = self._send_raw(
                request.connection, request.prepared, request.deadline, context, cursor=cursor)
            cursor = self._consume_read_page(request, context, result)
            more = cursor is not None
        return request.finish(_remaining)

    async def read_many_async(self, container, items, **kwargs):
        context = OperationContext("read_items")
        request = ReadManyRequest(container, items, kwargs, self._default_timeout, self._config["headers"])
        cursor = None
        more = bool(request.prepared.read_many_items)
        while more:
            result = await self._send_raw_async(
                request.connection, request.prepared, request.deadline, context, cursor=cursor,
            )
            cursor = self._consume_read_page(request, context, result)
            more = cursor is not None
        return request.finish(_remaining)

    def _prepare_write(self, container, op, kwargs):
        context = OperationContext(op)
        if op == "execute_item_batch":
            prepared, deadline, context.batch_size = prepare_batch(
                container, kwargs.pop("batch_operations"), kwargs.pop("partition_key"),
                kwargs, self._default_timeout, self._config["headers"],
            )
        else:
            prepared, deadline = prepare_write(
                container, op, kwargs, self._default_timeout, self._config["headers"])
        return container.client_connection, prepared, deadline, context

    def write(self, container, op, **kwargs):
        check_container = _deletes_missing_key(op, kwargs)
        connection, prepared, deadline, context = self._prepare_write(container, op, kwargs)
        if check_container:
            _reject_partitionless_container(container._get_properties(  # pylint: disable=protected-access
                **_container_read_options(prepared, deadline)))
        return self._send(connection, prepared, deadline, context)

    async def write_async(self, container, op, **kwargs):
        check_container = _deletes_missing_key(op, kwargs)
        connection, prepared, deadline, context = self._prepare_write(container, op, kwargs)
        if check_container:
            _reject_partitionless_container(await container._get_properties(  # pylint: disable=protected-access
                **_container_read_options(prepared, deadline)))
        return await self._send_async(connection, prepared, deadline, context)
