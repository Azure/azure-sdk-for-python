# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Send item reads and writes for both the synchronous and asynchronous clients."""
from __future__ import annotations

import asyncio  # pylint: disable=do-not-import-asyncio
from collections.abc import Mapping
from concurrent.futures import Future, TimeoutError as FutureTimeoutError
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import replace
from importlib import import_module
import inspect
import json
import os
from threading import Lock, Thread
import time
from types import SimpleNamespace
from urllib.parse import unquote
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
from ..partition_key import NonePartitionKeyValue
from ._async_credential_bridge import AsyncTokenCredentialBridge, _is_coroutine_method
from ._batch import check_batch_results, prepare_batch
from ._item_request import HEADERS_SET_PER_REQUEST, PreparedRead, binding_partition_key, item_settings, normalized_key
from ._item_logging import ItemDiagnosticsLog
from ._read_many import ReadManyRequest
from ._write_request import DELETE_ALL, prepare_write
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
    options = {"_resource_deadline": deadline}
    if prepared.settings.excluded_locations is not None:
        options["excluded_locations"] = list(prepared.settings.excluded_locations)
    return options


def _reject_partitionless_container(properties):
    # NonePartitionKeyValue on a container created without a partition key would need an empty key,
    # which this SDK does not send.
    if properties["partitionKey"].get("systemKey", False):
        raise ValueError(_PARTITIONLESS_DELETE)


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


@contextmanager
def _map_errors(binding, deadline, diagnostics_log, session, resource_path):
    try:
        yield
    except binding._DriverTransportError as exc:  # pylint: disable=protected-access
        if getattr(exc, "_cosmos_request_not_sent", False) is True:
            raise ServiceRequestError(message=str(exc)) from exc
        raise ServiceResponseError(message=str(exc)) from exc
    except binding._DriverResponseError as exc:  # pylint: disable=protected-access
        if len(exc.args) != 1:
            raise RuntimeError("The item operation error response has an unexpected format.") from exc
        response = _Response(exc.args[0])
        diagnostics_log.log(response)
        raise response.error(session, resource_path, query=diagnostics_log.operation == "query_items") from exc
    except (TimeoutError, asyncio.TimeoutError, FutureTimeoutError) as exc:
        attributes = BaseException.__dict__["__dict__"].__get__(exc)
        if attributes.get("_cosmos_credential_error") is True or (
            deadline is None and attributes.get("_cosmos_client_operation_timeout") is not True
        ):
            raise
        raise _timeout_error(exc, attributes) from exc
    except getattr(binding, "_UnsupportedQueryFeatureError", ()) as exc:
        if diagnostics_log.operation == "query_items":
            raise UnsupportedQueryError.from_driver(exc) from exc
        raise


def _finish(raw, connection, hook, deadline, session, diagnostics_log, resource_path):
    response = _Response(raw)
    diagnostics_log.log(response)
    headers = response.headers
    # A failed reply still replaces the client's last response headers; only the hook is skipped.
    connection.last_response_headers = headers.copy()
    if not 200 <= response.status_code < 300 and not (
        diagnostics_log.operation == "read_item" and response.status_code == 304
    ):
        raise response.error(session, resource_path)
    data = json.loads(response.body().decode("utf-8")) if response.body() else {}
    is_batch = diagnostics_log.operation == "execute_item_batch"
    if is_batch:
        check_batch_results(data, headers)
    item = None if is_batch else CosmosDict(data, response_headers=headers)
    if session and headers.get(HttpHeaders.SessionToken):
        # A batch has no single item's self link. Its headers identify the container.
        session.update_session(connection, {} if is_batch else item, headers)
    deleted = diagnostics_log.operation in ("delete_item", "delete_all_items_by_partition_key")
    if diagnostics_log.operation != "upsert_item" and not deleted:
        _remaining(deadline)
    if hook is not None:
        if deleted:
            hook_body = None
        elif diagnostics_log.operation in ("replace_item", "upsert_item", "execute_item_batch"):
            hook_body = data
        else:
            hook_body = CosmosDict(deepcopy(data), response_headers=headers.copy())
        returned = hook(headers.copy(), hook_body)
        if inspect.iscoroutine(returned):
            returned.close()
        if inspect.isawaitable(returned) or inspect.isasyncgen(returned):
            raise TypeError(f"{diagnostics_log.operation} response_hook must be synchronous.")
    if is_batch:
        return CosmosList(data, response_headers=headers)
    return None if deleted else item


class ItemOperationClient:
    # This is an internal helper, not a public SDK client, so the public client rules do not apply.
    # pylint: disable=client-accepts-api-version-keyword,missing-client-constructor-parameter-credential
    # pylint: disable=missing-client-constructor-parameter-kwargs,client-method-missing-type-annotations
    # pylint: disable=client-method-name-no-double-underscore,specify-parameter-names-in-call
    # pylint: disable=too-many-instance-attributes,protected-access
    def __init__(self, options, read_consistency_strategy=None, availability_strategy=None):
        for name in ("consistency_level", "consistencyLevel"):
            if name in options:
                raise TypeError(f"{name} has been removed; use read_consistency_strategy instead.")
        self._default_timeout = options.get("timeout")
        # None leaves hedging to the default (on). False turns it off. True or a mapping turns it on.
        self._hedging_enabled = None if availability_strategy is None else availability_strategy is not False
        self._log_options = {name: options.get(name) for name in
                           ("logger", "logging_enable", "enable_diagnostics_logging")}
        self._strategy = validate_read_consistency_strategy(read_consistency_strategy)
        self._config = {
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
        self._binding = None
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
            for name in self._config["headers"]:
                reject_unsupported_header(name)
                if name.lower() in ("if-match", "if-none-match"):
                    raise TypeError(f"{name} cannot be a client-wide header.")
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
        return self._binding.refresh_container_if_recreated(*args)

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
        headers, settings, deadline = item_settings(kwargs, hook, defaults, client_headers=self._config["headers"])
        item_id = item if isinstance(item, str) else None
        link = None if item_id is not None else item["_self"]
        if item_id is None and not isinstance(link, str):
            raise TypeError("An item's _self link must be a string.")
        cached = connection._container_properties_cache.get(container.container_link, {})
        if cached.get("_rid"):
            headers.pop("x-ms-cosmos-intended-collection-rid", None)
            settings = replace(settings, resource=replace(settings.resource, container_rid=cached["_rid"]))
        session = self._read_session(connection, settings)
        return connection, headers, settings, deadline, item_id, link, session

    def _read_session(self, connection, settings):
        strategy = settings.read_consistency_strategy or self._strategy
        session = connection.session if strategy in (None, "Session", "Default") else None
        if strategy == "Session" and session is None:
            session = connection._item_session
        return session

    @staticmethod
    def _session_args(connection, path, pk, settings, deadline):
        # Here None means the partition key value is JSON null. The session cache treats a plain
        # None as "all partitions", so pass the null value inside a list.
        if pk is None:
            pk = [None]
        options = {"partitionKey": pk}
        if settings.excluded_locations is not None:
            options["excludedLocations"] = list(settings.excluded_locations)
        if deadline is not None:
            options["timeout"] = _remaining(deadline)
        return (path, pk, connection._container_properties_cache, connection._routing_map_provider, None, options)

    @staticmethod
    def _read_many_session_args(request):
        # A read-many plan can span ranges, so use the container's compound token.
        connection = request.connection
        return (request.prepared.container_link, None, connection._container_properties_cache,
                connection._routing_map_provider, None, {})

    @staticmethod
    def _needs_container_properties(container, connection, session):
        # Finding the session token for a read needs the container's partition key definition.
        # Item writes do not load it, so load it once when a token is saved for this container.
        if container.container_link in connection._container_properties_cache:
            return False
        tokens = session.session_container
        link = container.container_link
        # The service returns the container name URL-encoded, for example with a space as %20.
        rid = tokens.collection_name_to_rid.get(link) or next(
            (saved for name, saved in list(tokens.collection_name_to_rid.items()) if unquote(name) == link), None)
        return rid in tokens.rid_to_session_token

    def read(self, container, item, partition_key, hook, **kwargs):
        diagnostics_log = ItemDiagnosticsLog(self._log_options, kwargs)
        connection, headers, settings, deadline, item_id, link, session = self._prepare(container, item, hook, kwargs)
        pk = normalized_key(partition_key)
        key = binding_partition_key(pk)
        path = link or container.container_link
        if session is not None and not settings.session_token:
            if self._needs_container_properties(container, connection, session):
                container._get_properties(**({} if deadline is None else {"timeout": _remaining(deadline)}))
            token = session.get_session_token(*self._session_args(connection, path, pk, settings, deadline))
            if token:
                settings = replace(settings, session_token=token)
        prepared = PreparedRead(container.container_link, item_id, link, key, settings, headers)
        return self._send(
            connection, prepared, hook, deadline, session=session, diagnostics_log=diagnostics_log, path=path
        )

    def _send(self, connection, prepared, hook, deadline, *, session, diagnostics_log, path):
        raw = self._send_raw(connection, prepared, deadline, session, diagnostics_log, path)
        return _finish(raw, connection, hook, deadline, session, diagnostics_log, path)

    # pylint: disable-next=client-method-has-more-than-5-positional-arguments
    def _send_raw(self, connection, prepared, deadline, session, diagnostics_log, path, *, feed_state=None, **options):
        _remaining(deadline)
        binding, future = self._acquire(connection, None)
        with _map_errors(binding, deadline, diagnostics_log, session, path):
            cursor = feed_state.ensure_cursor(binding) if feed_state is not None else None
            handle = future.result(_remaining(deadline))
            if cursor is not None:
                return binding.fetch_page_with_cursor(
                    handle, prepared, cursor, timeout_seconds=_remaining(deadline)
                )
            send = getattr(binding, prepared.op)
            return send(handle, prepared, **options, timeout_seconds=_remaining(deadline))

    async def read_async(self, container, item, partition_key, hook, **kwargs):
        diagnostics_log = ItemDiagnosticsLog(self._log_options, kwargs)
        connection, headers, settings, deadline, item_id, link, session = self._prepare(container, item, hook, kwargs)
        pk = normalized_key(partition_key)
        key = binding_partition_key(pk)
        path = link or container.container_link
        if session is not None and not settings.session_token:
            if self._needs_container_properties(container, connection, session):
                await container._get_properties(**({} if deadline is None else {"timeout": _remaining(deadline)}))
            token = await session.get_session_token_async(*self._session_args(connection, path, pk, settings, deadline))
            if token:
                settings = replace(settings, session_token=token)
        prepared = PreparedRead(container.container_link, item_id, link, key, settings, headers)
        return await self._send_async(
            connection, prepared, hook, deadline, session=session, diagnostics_log=diagnostics_log, path=path
        )

    async def _send_async(self, connection, prepared, hook, deadline, *, session, diagnostics_log, path):
        raw = await self._send_raw_async(connection, prepared, deadline, session, diagnostics_log, path)
        return _finish(raw, connection, hook, deadline, session, diagnostics_log, path)

    # pylint: disable-next=client-method-has-more-than-5-positional-arguments
    async def _send_raw_async(self, connection, prepared, deadline, session, diagnostics_log, path,
                              *, feed_state=None, enforce_timeout=False, **options):
        _remaining(deadline)
        binding, future = self._acquire(connection, asyncio.get_running_loop())
        with _map_errors(binding, deadline, diagnostics_log, session, path):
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
                    handle, prepared, cursor, timeout_seconds=remaining
                )
            else:
                send = getattr(binding, prepared.op + "_async")
                operation = send(handle, prepared, **options, timeout_seconds=remaining)
            if (enforce_timeout or feed_state is not None or prepared.op == "read_items") and remaining is not None:
                return await asyncio.wait_for(operation, remaining)
            return await operation

    def _prepare_feed_page(self, state, deadline):
        prepared, token = state.page_request()
        diagnostics_log = ItemDiagnosticsLog(self._log_options, state.config.tracing, prepared.op)
        settings = replace(prepared.settings, timeout_seconds=_remaining(deadline),
                           query=replace(prepared.settings.query, continuation=token))
        return replace(prepared, settings=settings), diagnostics_log

    def fetch_feed_page(self, state, deadline):
        prepared, diagnostics_log = self._prepare_feed_page(state, deadline)
        raw = self._send_raw(state.config.connection, prepared, deadline, None, diagnostics_log,
                             prepared.container_link, feed_state=state)
        return self._feed_response(raw, diagnostics_log, state)

    async def fetch_feed_page_async(self, state, deadline):
        prepared, diagnostics_log = self._prepare_feed_page(state, deadline)
        raw = await self._send_raw_async(state.config.connection, prepared, deadline, None, diagnostics_log,
                                         prepared.container_link, feed_state=state)
        return self._feed_response(raw, diagnostics_log, state)

    @staticmethod
    def _feed_response(raw, diagnostics_log, state):
        response = _Response(raw)
        diagnostics_log.log(response)
        if not state.accepts(response.status_code):
            state.config.connection.last_response_headers = response.headers.copy()
            raise response.error(None, state.config.prepared.container_link, query=state.is_query)
        return response

    @staticmethod
    def _consume_read_page(request, diagnostics_log, result, session):
        cursor, paths, raw = result
        if raw is not None:
            response = _Response(raw)
            diagnostics_log.log(response)
            request.consume(response, paths, session)
        return cursor

    def read_many(self, container, items, **kwargs):
        diagnostics_log = ItemDiagnosticsLog(self._log_options, kwargs, "read_items")
        request = ReadManyRequest(container, items, kwargs, self._default_timeout, self._config["headers"])
        session = self._read_session(request.connection, request.prepared.settings)
        if request.identities and session is not None and request.prepared.settings.session_token is None:
            if self._needs_container_properties(container, request.connection, session):
                container._get_properties(
                    **({} if request.deadline is None else {"timeout": _remaining(request.deadline)}))
            request.set_session_token(session.get_session_token(*self._read_many_session_args(request)))
        cursor = None
        while request.identities:
            result = self._send_raw(
                request.connection, request.prepared, request.deadline, session, diagnostics_log,
                container.container_link, cursor=cursor,
            )
            cursor = self._consume_read_page(request, diagnostics_log, result, session)
            if cursor is None:
                break
        return request.finish(_remaining)

    async def read_many_async(self, container, items, **kwargs):
        diagnostics_log = ItemDiagnosticsLog(self._log_options, kwargs, "read_items")
        request = ReadManyRequest(container, items, kwargs, self._default_timeout, self._config["headers"])
        session = self._read_session(request.connection, request.prepared.settings)
        if request.identities and session is not None and request.prepared.settings.session_token is None:
            if self._needs_container_properties(container, request.connection, session):
                await container._get_properties(
                    **({} if request.deadline is None else {"timeout": _remaining(request.deadline)}))
            request.set_session_token(await session.get_session_token_async(*self._read_many_session_args(request)))
        cursor = None
        while request.identities:
            result = await self._send_raw_async(
                request.connection, request.prepared, request.deadline, session, diagnostics_log,
                container.container_link, cursor=cursor,
            )
            cursor = self._consume_read_page(request, diagnostics_log, result, session)
            if cursor is None:
                break
        return request.finish(_remaining)

    def _prepare_write(self, container, op, hook, kwargs):
        diagnostics_log = ItemDiagnosticsLog(self._log_options, kwargs, op)
        if op == "execute_item_batch":
            prepared, deadline, pk = prepare_batch(
                container, kwargs.pop("batch_operations"), kwargs.pop("partition_key"),
                kwargs, hook, self._default_timeout, self._config["headers"],
            )
        else:
            prepared, deadline, pk = prepare_write(
                container, op, kwargs, hook, self._default_timeout, self._config["headers"])
        connection = container.client_connection
        path = prepared.item_self_link or container.container_link
        session = connection.session if connection.session is not None else connection._item_session
        args = None
        use_session = connection.session is not None and (
            op == "execute_item_batch" or connection.UseMultipleWriteLocations)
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
        return connection, prepared, deadline, session, diagnostics_log, path, args

    def write(self, container, op, hook, **kwargs):
        check_container = _deletes_missing_key(op, kwargs)
        connection, prepared, deadline, session, diagnostics_log, path, args = self._prepare_write(
            container, op, hook, kwargs)
        if check_container:
            _reject_partitionless_container(container._get_properties(  # pylint: disable=protected-access
                **_container_read_options(prepared, deadline)))
        if args is not None:
            token = session.get_session_token(*args)
            if token:
                prepared = replace(prepared, settings=replace(prepared.settings, session_token=token))
        return self._send(
            connection, prepared, hook, deadline, session=session, diagnostics_log=diagnostics_log, path=path
        )

    async def write_async(self, container, op, hook, **kwargs):
        check_container = _deletes_missing_key(op, kwargs)
        connection, prepared, deadline, session, diagnostics_log, path, args = self._prepare_write(
            container, op, hook, kwargs)
        if check_container:
            _reject_partitionless_container(await container._get_properties(  # pylint: disable=protected-access
                **_container_read_options(prepared, deadline)))
        if args is not None:
            token = await session.get_session_token_async(*args)
            if token:
                prepared = replace(prepared, settings=replace(prepared.settings, session_token=token))
        return await self._send_async(
            connection, prepared, hook, deadline, session=session, diagnostics_log=diagnostics_log, path=path
        )
