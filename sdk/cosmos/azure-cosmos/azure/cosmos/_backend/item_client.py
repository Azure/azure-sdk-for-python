# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Send item reads and writes for both the synchronous and asynchronous clients."""
from __future__ import annotations

import asyncio
from collections.abc import Mapping
from concurrent.futures import Future, TimeoutError as FutureTimeoutError
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import replace
import inspect
import json
import os
from threading import Lock, Thread
import time
from types import SimpleNamespace
from weakref import WeakValueDictionary

from azure.core.exceptions import ODataV4Format, ServiceRequestError, ServiceResponseError
from azure.core.utils import CaseInsensitiveDict

from .._constants import _Constants
from .._cosmos_responses import CosmosDict, CosmosList
from ..exceptions import (
    CosmosAccessConditionFailedError, CosmosClientTimeoutError, CosmosHttpResponseError,
    CosmosResourceExistsError, CosmosResourceNotFoundError,
)
from ..http_constants import HttpHeaders, StatusCodes, SubStatusCodes
from ._async_credential_bridge import AsyncTokenCredentialBridge, _is_coroutine_method
from ._batch import check_batch_results, prepare_batch
from ._item_request import PreparedRead, binding_partition_key, item_settings, normalized_key
from ._item_telemetry import ItemTelemetry
from ._read_many import ReadManyRequest
from ._write_request import prepare_write
from .errors import UnsupportedAggregateQueryFormat, UnsupportedQueryError
from .read_consistency import validate_read_consistency_strategy
from .request_settings import binding_settings_contract_error, reject_unsupported_header


def _remaining(deadline):
    if deadline is None:
        return None
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise CosmosClientTimeoutError()
    return seconds


class _RequestEntityTooLargeFormat(ODataV4Format):
    """Some 413 responses carry a list of messages but omit the service error code."""

    def __init__(self, value):
        if isinstance(value, Mapping) and "error" not in value and not value.get("code"):
            errors = value.get("Errors")
            if isinstance(errors, list) and errors and all(isinstance(entry, str) for entry in errors):
                value = {**value, "code": "RequestEntityTooLarge", "message": value.get("message") or "\n".join(errors)}
        super().__init__(value)


class _Response:
    def __init__(self, raw):
        if not isinstance(raw, tuple) or len(raw) != 5:
            raise RuntimeError("The item operation response has an unexpected format.")
        self.status_code, self.sub_status, headers, body, diagnostics = raw
        self._body = bytes(body or b"")
        self.headers = CaseInsensitiveDict(headers or {})
        self.reason = ""
        self.diagnostics = None if diagnostics is None else str(diagnostics)
        if self.diagnostics is not None:
            self.headers["x-ms-cosmos-sdk-diagnostics"] = self.diagnostics
        charge = self.headers.get("x-ms-request-charge")
        if charge is not None and not isinstance(charge, str):
            self.headers["x-ms-request-charge"] = str(float(charge))

    def text(self, encoding=None):
        return self._body.decode(encoding or "utf-8", errors="replace")

    def body(self):
        return self._body

    def error(self, session, resource_path, *, query=False):
        cls = {404: CosmosResourceNotFoundError, 409: CosmosResourceExistsError,
               412: CosmosAccessConditionFailedError}.get(self.status_code, CosmosHttpResponseError)
        kwargs = {"error_format": _RequestEntityTooLargeFormat} if self.status_code == 413 else {}
        if query and self.status_code == 400 and self.headers.get("x-ms-substatus", self.sub_status) in (1004, "1004"):
            kwargs["error_format"] = UnsupportedAggregateQueryFormat
        error = cls(status_code=self.status_code, sub_status=self.sub_status or None,
                    response=self, message=self.text(), **kwargs)
        if (session is not None and error.status_code == StatusCodes.NOT_FOUND
                and error.sub_status == SubStatusCodes.READ_SESSION_NOTAVAILABLE):
            session.session_container.clear_session_token_for_read(resource_path)
        return error


def _timeout_error(exc, attributes):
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


@contextmanager
def _map_errors(binding, deadline, telemetry, session, resource_path):
    try:
        yield
    except binding._DriverTransportError as exc:
        telemetry.error(exc)
        error = ServiceRequestError if getattr(exc, "_cosmos_request_not_sent", False) is True else ServiceResponseError
        raise error(message=str(exc)) from exc
    except binding._DriverResponseError as exc:
        telemetry.error(exc)
        if len(exc.args) != 1:
            raise RuntimeError("The item operation error response has an unexpected format.") from exc
        response = _Response(exc.args[0])
        telemetry.log(response)
        raise response.error(session, resource_path, query=telemetry.operation == "query_items") from exc
    except (TimeoutError, asyncio.TimeoutError, FutureTimeoutError) as exc:
        telemetry.error(exc)
        attributes = BaseException.__dict__["__dict__"].__get__(exc)
        if deadline is None or attributes.get("_cosmos_credential_error") is True:
            raise
        raise _timeout_error(exc, attributes) from exc
    except Exception as exc:
        telemetry.error(exc)
        if telemetry.operation == "query_items" and isinstance(exc, getattr(binding, "_UnsupportedQueryFeatureError", ())):
            raise UnsupportedQueryError.from_driver(exc) from exc
        raise


def _finish(raw, connection, hook, deadline, session, telemetry, resource_path):
    response = _Response(telemetry.response(raw))
    telemetry.log(response)
    headers = response.headers
    # A failed reply still replaces the client's last response headers; only the hook is skipped.
    connection.last_response_headers = headers.copy()
    if not 200 <= response.status_code < 300 and not (
        telemetry.operation == "read_item" and response.status_code == 304
    ):
        raise response.error(session, resource_path)
    data = json.loads(response.body().decode("utf-8")) if response.body() else {}
    is_batch = telemetry.operation == "execute_item_batch"
    if is_batch:
        check_batch_results(data, headers)
    item = None if is_batch else CosmosDict(data, response_headers=headers)
    if session and headers.get(HttpHeaders.SessionToken):
        # A batch has no single item's self link. Its headers identify the container.
        session.update_session(connection, {} if is_batch else item, headers)
    deleted = telemetry.operation in ("delete_item", "delete_all_items_by_partition_key")
    if telemetry.operation != "upsert_item" and not deleted:
        _remaining(deadline)
    if hook is not None:
        if deleted:
            hook_body = None
        elif telemetry.operation in ("replace_item", "upsert_item", "execute_item_batch"):
            hook_body = data
        else:
            hook_body = CosmosDict(deepcopy(data), response_headers=headers.copy())
        returned = hook(headers.copy(), hook_body)
        if inspect.iscoroutine(returned):
            returned.close()
        if inspect.isawaitable(returned) or inspect.isasyncgen(returned):
            raise TypeError(f"{telemetry.operation} response_hook must be synchronous.")
    if is_batch:
        return CosmosList(data, response_headers=headers)
    return None if deleted else item


class ItemOperationClient:
    def __init__(self, options, read_consistency_strategy=None):
        for name in ("consistency_level", "consistencyLevel"):
            if name in options:
                raise TypeError(f"{name} has been removed; use read_consistency_strategy instead.")
        self._default_timeout = options.get("timeout")
        self._telemetry = {name: options.get(name) for name in
                           ("logger", "logging_enable", "enable_diagnostics_logging", "tracing_attributes")}
        self._strategy = validate_read_consistency_strategy(read_consistency_strategy)
        self._config = {
            "user_agent_suffix": options.get("user_agent_suffix"),
            "utf8_decoding_mode": options.pop("utf8_decoding_mode", None),
            "headers": dict(options.get("headers") or {}),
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
        self._binding = None
        self._handle = None
        self._bridge = None
        self._closed = False

    def metadata_lock(self, link, candidate):
        """Coalesce concurrent cold reads across proxies without retaining unused locks."""
        with self._lock:
            return self._metadata_locks.setdefault(link, candidate)

    def _acquire(self, connection, loop):
        from .. import _rust  # Load the extension only when an item operation needs it.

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
            for name in self._config["headers"]:
                reject_unsupported_header(name)
                if name.lower() in ("if-match", "if-none-match"):
                    raise TypeError(f"{name} cannot be a client-wide header.")
            config = SimpleNamespace(
                **self._config, preferred_locations=tuple(policy.PreferredLocations or ()),
                excluded_locations=tuple(policy.ExcludedLocations or ()),
                throttling_max_retry_count=(policy.RetryOptions.MaxRetryAttemptCount if self._throttle_count is None
                                            else self._throttle_count),
                throttling_max_retry_wait_time_seconds=(policy.RetryOptions.MaxWaitTimeInSeconds
                                                        if self._throttle_wait is None else self._throttle_wait),
                hedging_threshold_ms=getattr(connection.availability_strategy, "threshold_ms", None),
                read_consistency_strategy=self._strategy,
            )
            bridge = None
            if credential is not None and loop is not None and (
                hasattr(credential, "__aenter__") or _is_coroutine_method(credential, "get_token")
                or _is_coroutine_method(credential, "get_token_info")
            ):
                bridge = AsyncTokenCredentialBridge.acquire(credential, loop=loop)
                credential = bridge
            future = Future()
            self._binding, self._bridge, self._acquisition = _rust, bridge, future
            args = (connection.url_connection, connection.master_key, config)
            if credential is not None:
                args += (credential,)
            # Account discovery can request credentials. Run setup on another thread so it
            # doesn't block the credential's event loop or hold the lock during discovery.
            Thread(target=self._initialize, args=(future, _rust, args), daemon=True).start()
            return _rust, future

    def _initialize(self, future, binding, args):
        try:
            handle = binding.acquire_driver_handle(*args)
            with self._lock:
                if not self._closed:
                    self._handle = handle
                    future.set_result(handle)
                    return
            binding.release_driver_handle(handle)
            raise RuntimeError("The Cosmos client is closed.")
        except BaseException as exc:
            with self._lock:
                self._acquisition = None
                bridge, self._bridge = self._bridge, None
            if bridge is not None:
                bridge._close_cosmos_async_bridge()
            future.set_exception(exc)

    def close(self):
        with self._lock:
            self._closed = True
            handle, self._handle = self._handle, None
            bridge, self._bridge = self._bridge, None
            self._acquisition = None
        try:
            if handle is not None:
                self._binding.release_driver_handle(handle)
        finally:
            if bridge is not None:
                bridge._close_cosmos_async_bridge()

    def __del__(self):
        try:
            self.close()
        except Exception:  # Never raise during interpreter shutdown or failed construction.
            pass

    def refresh_recreated_container(self, container_link, rid, options):
        """Update the driver's copy of a container that was deleted and created again.

        ``container.read()`` calls this with the resource ID it just read and its
        request options. Any request this makes uses the time left in the read's
        time limit and skips the read's excluded regions. If item operations have
        not started yet, or the time is up, nothing is done.
        """
        args = self._refresh_args(container_link, rid, options)
        if args is None:
            return False
        return self._binding.refresh_container_if_recreated(*args)

    async def refresh_recreated_container_async(self, container_link, rid, options):
        """Async form of ``refresh_recreated_container``."""
        args = self._refresh_args(container_link, rid, options)
        if args is None:
            return False
        return await self._binding.refresh_container_if_recreated_async(*args)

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

    def _prepare(self, container, item, hook, kwargs):
        options = kwargs.get("request_options", kwargs.get("feed_options")) or {}
        if kwargs.get("timeout", options.get("timeout")) is None:
            kwargs["timeout"] = self._default_timeout
        connection = container.client_connection
        defaults = CaseInsensitiveDict(connection.default_headers)
        headers, settings, deadline = item_settings(kwargs, hook, defaults)
        item_id = item if isinstance(item, str) else None
        link = None if item_id is not None else item["_self"]
        if item_id is None and not isinstance(link, str):
            raise TypeError("An item's _self link must be a string.")
        cached = connection._container_properties_cache.get(container.container_link, {})
        if cached.get("_rid"):
            headers.pop("x-ms-cosmos-intended-collection-rid", None)
            settings = replace(settings, resource=replace(settings.resource, container_rid=cached["_rid"]))
        strategy = settings.read_consistency_strategy or self._strategy
        session = connection.session if strategy in (None, "Session", "Default") else None
        if strategy == "Session" and session is None:
            session = connection._item_session
        return connection, headers, settings, deadline, item_id, link, session

    @staticmethod
    def _session_args(connection, path, pk, settings, deadline):
        # For the SDK's session cache, None means "any partition". Wrap it so it is read as the JSON null key.
        if pk is None:
            pk = [None]
        options = {"partitionKey": pk}
        if settings.excluded_locations is not None:
            options["excludedLocations"] = list(settings.excluded_locations)
        if deadline is not None:
            options["timeout"] = _remaining(deadline)
        return (path, pk, connection._container_properties_cache, connection._routing_map_provider, None, options)

    def read(self, container, item, partition_key, hook, **kwargs):
        telemetry = ItemTelemetry(self._telemetry, kwargs, container.container_link)
        connection, headers, settings, deadline, item_id, link, session = self._prepare(container, item, hook, kwargs)
        pk = normalized_key(partition_key)
        key = binding_partition_key(pk)
        path = link or container.container_link
        if session is not None and not settings.session_token:
            token = session.get_session_token(*self._session_args(connection, path, pk, settings, deadline))
            if token:
                settings = replace(settings, session_token=token)
        prepared = PreparedRead(container.container_link, item_id, link, key, settings, headers)
        return self._send(connection, prepared, hook, deadline, session, telemetry, path)

    def _send(self, connection, prepared, hook, deadline, session, telemetry, path):
        raw = self._send_raw(connection, prepared, deadline, session, telemetry, path)
        return _finish(raw, connection, hook, deadline, session, telemetry, path)

    def _send_raw(self, connection, prepared, deadline, session, telemetry, path, *, feed_state=None, **options):
        _remaining(deadline)
        binding, future = self._acquire(connection, None)
        with _map_errors(binding, deadline, telemetry, session, path):
            cursor = feed_state.ensure_cursor(binding) if feed_state is not None else None
            handle = future.result(_remaining(deadline))
            if cursor is not None:
                return binding.fetch_page_with_cursor(
                    handle, prepared, cursor, **telemetry.request_options(_remaining(deadline))
                )
            send = getattr(binding, prepared.op)
            return send(handle, prepared, **options, **telemetry.request_options(_remaining(deadline)))

    async def read_async(self, container, item, partition_key, hook, **kwargs):
        telemetry = ItemTelemetry(self._telemetry, kwargs, container.container_link)
        connection, headers, settings, deadline, item_id, link, session = self._prepare(container, item, hook, kwargs)
        pk = normalized_key(partition_key)
        key = binding_partition_key(pk)
        path = link or container.container_link
        if session is not None and not settings.session_token:
            token = await session.get_session_token_async(*self._session_args(connection, path, pk, settings, deadline))
            if token:
                settings = replace(settings, session_token=token)
        prepared = PreparedRead(container.container_link, item_id, link, key, settings, headers)
        return await self._send_async(connection, prepared, hook, deadline, session, telemetry, path)

    async def _send_async(self, connection, prepared, hook, deadline, session, telemetry, path):
        raw = await self._send_raw_async(connection, prepared, deadline, session, telemetry, path)
        return _finish(raw, connection, hook, deadline, session, telemetry, path)

    async def _send_raw_async(self, connection, prepared, deadline, session, telemetry, path, *,
                              feed_state=None, enforce_timeout=False, **options):
        _remaining(deadline)
        binding, future = self._acquire(connection, asyncio.get_running_loop())
        with _map_errors(binding, deadline, telemetry, session, path):
            if feed_state is not None:
                cursor = feed_state.ensure_cursor(binding)
            if future.done():
                handle = future.result()
            else:
                waiter = asyncio.wrap_future(future)
                waiter.add_done_callback(lambda done: None if done.cancelled() else done.exception())
                handle = await asyncio.wait_for(asyncio.shield(waiter), _remaining(deadline))
            remaining = _remaining(deadline)
            if feed_state is not None:
                operation = binding.fetch_page_with_cursor_async(
                    handle, prepared, cursor, **telemetry.request_options(remaining)
                )
            else:
                send = getattr(binding, prepared.op + "_async")
                operation = send(handle, prepared, **options, **telemetry.request_options(remaining))
            if (enforce_timeout or feed_state is not None or prepared.op == "read_items") and remaining is not None:
                return await asyncio.wait_for(operation, remaining)
            return await operation

    def _prepare_feed_page(self, state, deadline):
        prepared, token = state.page_request()
        telemetry = ItemTelemetry(self._telemetry, state.config.tracing, prepared.container_link, prepared.op)
        settings = replace(prepared.settings, timeout_seconds=_remaining(deadline),
                           query=replace(prepared.settings.query, continuation=token))
        return replace(prepared, settings=settings), telemetry

    def fetch_feed_page(self, state, deadline):
        prepared, telemetry = self._prepare_feed_page(state, deadline)
        raw = self._send_raw(state.config.connection, prepared, deadline, None, telemetry,
                             prepared.container_link, feed_state=state)
        return self._feed_response(raw, telemetry, state)

    async def fetch_feed_page_async(self, state, deadline):
        prepared, telemetry = self._prepare_feed_page(state, deadline)
        raw = await self._send_raw_async(state.config.connection, prepared, deadline, None, telemetry,
                                         prepared.container_link, feed_state=state)
        return self._feed_response(raw, telemetry, state)

    @staticmethod
    def _feed_response(raw, telemetry, state):
        response = _Response(telemetry.response(raw))
        telemetry.log(response)
        if not state.accepts(response.status_code):
            state.config.connection.last_response_headers = response.headers.copy()
            raise response.error(None, state.config.prepared.container_link, query=state.is_query)
        return response

    @staticmethod
    def _consume_read_page(request, telemetry, result):
        cursor, paths, raw = result
        if raw is not None:
            response = _Response(telemetry.response(raw))
            telemetry.log(response)
            request.consume(response, paths)
        return cursor

    def read_many(self, container, items, **kwargs):
        telemetry = ItemTelemetry(self._telemetry, kwargs, container.container_link, "read_items")
        request = ReadManyRequest(container, items, kwargs, self._default_timeout)
        cursor = None
        while request.identities:
            result = self._send_raw(
                request.connection, request.prepared, request.deadline, None, telemetry, container.container_link,
                cursor=cursor,
            )
            cursor = self._consume_read_page(request, telemetry, result)
            if cursor is None:
                break
        return request.finish(_remaining)

    async def read_many_async(self, container, items, **kwargs):
        telemetry = ItemTelemetry(self._telemetry, kwargs, container.container_link, "read_items")
        request = ReadManyRequest(container, items, kwargs, self._default_timeout)
        cursor = None
        while request.identities:
            result = await self._send_raw_async(
                request.connection, request.prepared, request.deadline, None, telemetry, container.container_link,
                cursor=cursor,
            )
            cursor = self._consume_read_page(request, telemetry, result)
            if cursor is None:
                break
        return request.finish(_remaining)

    def _prepare_write(self, container, op, hook, kwargs):
        telemetry = ItemTelemetry(self._telemetry, kwargs, container.container_link, op)
        if op == "execute_item_batch":
            prepared, deadline, pk = prepare_batch(
                container, kwargs.pop("batch_operations"), kwargs.pop("partition_key"),
                kwargs, hook, self._default_timeout,
            )
        else:
            prepared, deadline, pk = prepare_write(container, op, kwargs, hook, self._default_timeout)
        connection = container.client_connection
        path = prepared.item_self_link or container.container_link
        session = connection.session if connection.session is not None else connection._item_session
        args = None
        use_session = connection.session is not None and (op == "execute_item_batch" or connection.UseMultipleWriteLocations)
        if use_session and not prepared.settings.session_token:
            # Use the SDK's session cache only when the container's partition key is
            # already known. Otherwise the write itself looks up the container and reads the key.
            if prepared.partition_key.kind == "extract":
                cached = connection._container_properties_cache.get(container.container_link, {})
                definition = cached.get("partitionKey")
                if definition:
                    pk = connection._ExtractPartitionKey(definition, json.loads(prepared.body_bytes))
                    args = self._session_args(connection, path, pk, prepared.settings, deadline)
            else:
                args = self._session_args(connection, path, pk, prepared.settings, deadline)
        return connection, prepared, deadline, session, telemetry, path, args

    def write(self, container, op, hook, **kwargs):
        connection, prepared, deadline, session, telemetry, path, args = self._prepare_write(
            container, op, hook, kwargs)
        if args is not None:
            token = session.get_session_token(*args)
            if token:
                prepared = replace(prepared, settings=replace(prepared.settings, session_token=token))
        return self._send(connection, prepared, hook, deadline, session, telemetry, path)

    async def write_async(self, container, op, hook, **kwargs):
        connection, prepared, deadline, session, telemetry, path, args = self._prepare_write(
            container, op, hook, kwargs)
        if args is not None:
            token = await session.get_session_token_async(*args)
            if token:
                prepared = replace(prepared, settings=replace(prepared.settings, session_token=token))
        return await self._send_async(connection, prepared, hook, deadline, session, telemetry, path)
