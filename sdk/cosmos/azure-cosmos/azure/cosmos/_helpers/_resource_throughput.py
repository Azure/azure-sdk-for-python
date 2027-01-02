# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Find the offer using the resource self link, then read or replace it."""
import asyncio  # pylint: disable=do-not-import-asyncio
import hashlib
import re
import time
from collections.abc import Mapping
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass
from decimal import Decimal
from typing import Callable, Optional, Union

from azure.core.exceptions import AzureError, ServiceRequestError, ServiceResponseError
from azure.core.polling import AsyncLROPoller, AsyncPollingMethod, LROPoller, PollingMethod
from azure.core.utils import CaseInsensitiveDict

from .._base import _deserialize_throughput, _replace_throughput, _validate_throughput_fields
from .._backend._resource_request import (
    nested_options, prepare, request, request_async, resource_options,
)
from .._cosmos_responses import CosmosDict
from .._diagnostic_logging import attach_diagnostics, detached_operation, operation_logging
from ..diagnostics import CosmosDiagnostics
from ..exceptions import CosmosClientTimeoutError, CosmosHttpResponseError, CosmosResourceNotFoundError
from ..http_constants import SubStatusCodes
from ..offer import ThroughputProperties

_POLL_INTERVAL = 5.0
_CHARGE = "x-ms-request-charge"


class _OfferMetrics:
    def __init__(self):
        self.charge = None
        self._charge_complete = True
        self.started = time.monotonic()
        self.requests = None
        self.status = None
        self.sub_status = None
        self.headers = CaseInsensitiveDict()

    def record(self, response):
        self.headers = response.headers.copy()
        self.add_charge(response.request_charge)
        self.status = response.status_code
        self.sub_status = response.sub_status
        if response.request_count is not None:
            self.requests = (self.requests or 0) + response.request_count

    def polling_diagnostics(self, error=None, failed_requests=None):
        status, sub_status = self.status, self.sub_status
        activity = self.headers.get("x-ms-activity-id")
        requests = self.requests
        if error is not None and not isinstance(error, CosmosHttpResponseError):
            # A failed read without a response must not inherit the previous offer's status or activity ID.
            status = sub_status = activity = None
            count = failed_requests
            if count is None and error.__cause__ is not None:
                count = getattr(error.__cause__, "_cosmos_request_count", None)
            if count is not None:
                requests = (requests or 0) + count
        return CosmosDiagnostics(
            "begin_replace_throughput", round((time.monotonic() - self.started) * 1000, 2),
            status, sub_status, activity, requests,
            request_charge=float(self.charge) if self.charge is not None else None,
        )

    def add_charge(self, charge):
        if charge is None:
            self._charge_complete = False
            self.charge = None
        elif self._charge_complete:
            self.charge = (self.charge or Decimal(0)) + Decimal(charge)

    def apply(self, headers):
        if not self._charge_complete:
            headers.pop(_CHARGE, None)
        elif self.charge is not None:
            headers[_CHARGE] = str(self.charge)

    def snapshot(self):
        headers = self.headers.copy()
        self.apply(headers)
        return headers


def _target(settings: Union[int, ThroughputProperties], *, include_increment: bool) -> str:
    if isinstance(settings, int):
        return f"m{settings}"
    if settings.offer_throughput is not None:
        return f"m{settings.offer_throughput}"
    target = f"a{settings.auto_scale_max_throughput}"
    if include_increment and settings.auto_scale_increment_percent is not None:
        target += f":{settings.auto_scale_increment_percent}"
    return target


@dataclass
class _OfferIdentity:
    resource_link: Optional[str] = None
    offer_link: Optional[str] = None
    target: Optional[str] = None


class OfferOperation:
    def __init__(self, proxy, throughput, kwargs, *, replace, resume=False):
        self.client_connection = proxy.client_connection
        self.container = hasattr(proxy, "container_link")
        self.link = proxy.container_link if self.container else proxy.database_link
        self.throughput = throughput
        self.replace = replace
        if resume:
            if throughput is not None:
                raise ValueError("Pass either throughput or continuation_token, not both.")
        elif replace:
            validate_replacement_throughput(throughput)
        operation = "replace_throughput" if replace else "get_throughput"
        for options in (kwargs, kwargs.get("request_options"), kwargs.get("feed_options"), kwargs.get("options")):
            if isinstance(options, Mapping):
                for name, alias in (("session_token", "sessionToken"), ("max_item_count", "maxItemCount"),
                                    ("priority", "priorityLevel"), ("throughput_bucket", "throughputBucket"),
                                    ("read_consistency_strategy", "read_consistency_strategy")):
                    if name in options or alias in options:
                        method = "begin_replace_throughput" if replace else "get_throughput"
                        raise TypeError(f"{method}() does not support the '{name}' option.")
        self.nested = nested_options(self.client_connection, kwargs)
        self.options = resource_options(kwargs)
        self.kwargs = dict(kwargs, _resource_deadline=self.nested["_resource_deadline"])
        prepare(self.client_connection, operation, self.link, None, self.options, self.kwargs)
        self.metrics = _OfferMetrics()
        self.nested["_resource_metrics"] = self.kwargs["_resource_metrics"] = self.metrics
        self.identity = _OfferIdentity()

    @contextmanager
    def reporting(self):
        try:
            yield
        except Exception as error:
            # A credential's own error carries these values itself. Other errors carry them on their cause.
            attributes = BaseException.__dict__["__dict__"].__get__(error)
            partial = attributes.pop("_cosmos_offer_metrics", None)
            if partial is None:
                partial = getattr(error.__cause__, "_cosmos_offer_metrics", None)
            if partial is not None:
                charge, requests = partial
                self.metrics.add_charge(charge)
                self.metrics.requests = (self.metrics.requests or 0) + requests
            # A credential can raise the same error for several operations, and its headers describe its own
            # request. Never add this operation's charge to them; the diagnostics report it instead.
            if isinstance(error, (AzureError, ValueError)) and attributes.get("_cosmos_credential_error") is not True:
                if not hasattr(error, "headers"):
                    error.headers = CaseInsensitiveDict()
                self.metrics.apply(error.headers)
            raise

    def cached(self, proxy):
        if self.container:
            return self.client_connection._container_properties_cache.get(self.link)  # pylint: disable=protected-access
        return proxy._properties  # pylint: disable=protected-access

    def lookup(self, properties):
        self.identity.resource_link = properties["_self"]
        if self.container:
            self.options["containerRID"] = properties["_rid"]
        query = {"query": "SELECT * FROM root r WHERE r.resource=@link",
                 "parameters": [{"name": "@link", "value": properties["_self"]}]}
        return self.client_connection, "get_throughput", self.link, query, self.options, self.kwargs

    def read(self, offer):
        # The query reply may not say that a change is pending, so read the offer itself.
        self.identity.offer_link = offer["_self"]
        return self.client_connection, "read_offer", self.identity.offer_link, None, self.options, self.kwargs

    def pending(self) -> bool:
        return (self.metrics.status == 202
                or self.metrics.headers.get("x-ms-offer-replace-pending", "").lower() == "true")

    def token_prefix(self, target: str) -> str:
        endpoint = self.client_connection.url_connection.rstrip("/").lower()
        scope = hashlib.sha256(f"{endpoint}\0{self.link}\0{target}".encode()).hexdigest()
        return f"tp2.{scope}."

    def continuation_token(self) -> str:
        target = self.identity.target
        return f"{self.token_prefix(target)}{target}.{self.identity.offer_link}"

    def validate_scope(self, token: str) -> None:
        pattern = r"tp2\.[0-9a-f]{64}\.(m\d+|a\d+(?::\d+)?)\.offers/[\w+=-]+/?"
        match = re.fullmatch(pattern, token, re.ASCII) if isinstance(token, str) else None
        if not match:
            raise ValueError("Invalid throughput continuation token.")
        if not token.startswith(self.token_prefix(match.group(1))):
            raise ValueError("The throughput continuation token does not match this account or resource.")
        self.identity.target = match.group(1)

    def resume(self, properties, response) -> None:
        offers = self.offers(response)
        if len(offers) != 1 or offers[0].get("resource") != properties["_self"] or not offers[0].get("_self"):
            raise ValueError("The throughput continuation token does not match the current resource.")
        # Poll only the link returned by the resource lookup, never a link supplied by the token.
        self.identity.offer_link = offers[0]["_self"]

    def replacement(self, offer):
        updated = deepcopy(offer)
        _replace_throughput(self.throughput, updated)
        self.identity.target = _target(self.throughput, include_increment=True)
        self.identity.offer_link = updated["_self"]
        return self.client_connection, "replace_throughput", self.link, updated, self.options, self.kwargs

    @contextmanager
    def poll(self):
        kwargs = {"timeout": self.nested["timeout"], "_resource_metrics": self.metrics}
        with operation_logging(self, "read_offer", timeout=kwargs["timeout"]) as summary:
            try:
                yield self.client_connection, "read_offer", self.identity.offer_link, None, self.options, kwargs
            except (ServiceRequestError, ServiceResponseError) as error:
                attributes = BaseException.__dict__["__dict__"].__get__(error)
                # A credential's own error doesn't carry the request count, so read it from this operation.
                failed_requests = summary.requests if attributes.get("_cosmos_credential_error") is True else None
                attach_diagnostics(attributes, self.metrics.polling_diagnostics(error, failed_requests))
                raise
        summary.finish(None)

    @staticmethod
    def offers(envelope):
        offers = envelope.get("Offers")
        if not isinstance(offers, list) or not all(isinstance(offer, dict) for offer in offers):
            raise ValueError("The throughput response did not contain a valid list of offers.")
        return offers

    def finish(self, response):
        headers = self.metrics.snapshot()
        if response is None:
            result = ThroughputProperties(properties=CosmosDict({}, response_headers=headers))
            result.is_replace_pending = True
        else:
            if not isinstance(response.get("content"), dict):
                raise ValueError("The completed throughput response did not contain offer settings.")
            result = _deserialize_throughput([CosmosDict(response, response_headers=headers)])
            result.is_replace_pending = self.pending()
            identity = self.identity
            if self.replace and not result.is_replace_pending and (
                response.get("_self", identity.offer_link) != identity.offer_link
                or response.get("resource", identity.resource_link) != identity.resource_link
                or _target(result, include_increment=":" in identity.target) != identity.target
            ):
                error = AzureError("The current offer does not match the requested throughput change.")
                error.headers = headers
                error.diagnostics = self.metrics.polling_diagnostics()
                raise error
        if self.replace:
            result._diagnostics = self.metrics.polling_diagnostics()  # pylint: disable=protected-access
        return result

    def recoverable(self, error):
        return (self.container and error.status_code == 400
                and error.sub_status == SubStatusCodes.COLLECTION_RID_MISMATCH)

    def missing(self):
        if not self.replace:
            return None
        if self.container:
            message = (
                "This container has no dedicated throughput. If it shares its database's throughput, "
                "call database.begin_replace_throughput() to change the shared throughput."
            )
        else:
            message = (
                "This database has no shared throughput. To change a container's dedicated throughput, "
                "call container.begin_replace_throughput()."
            )
        raise CosmosResourceNotFoundError(
            status_code=404, sub_status=SubStatusCodes.CLIENT_NO_THROUGHPUT_OFFER_FOR_RESOURCE,
            message=message,
        )


class _OfferPolling:
    operation: OfferOperation
    _deserialize: Callable
    _result: Optional[ThroughputProperties]
    _status: str

    def initialize(self, client, initial_response, deserialization_callback):
        self.operation = client
        self._deserialize = deserialization_callback
        self._result = initial_response
        self._status = "InProgress" if initial_response is None or initial_response.is_replace_pending else "Succeeded"

    def status(self) -> str:
        return self._status

    def finished(self) -> bool:
        return self._status != "InProgress"

    def get_continuation_token(self) -> str:
        return self.operation.continuation_token()

    @classmethod
    def from_continuation_token(cls, continuation_token, **kwargs):
        operation = kwargs["operation"]
        if continuation_token != operation.continuation_token():
            raise ValueError("The throughput continuation token does not match the current offer.")
        return operation, None, operation.finish

    def resource(self) -> ThroughputProperties:
        if self._result is None or self._result.is_replace_pending:
            error = CosmosClientTimeoutError(
                "The throughput change is still pending. Wait again or resume with the continuation token."
            )
            error.continuation_token = self.get_continuation_token()
            error.headers = self.operation.metrics.snapshot()
            error._diagnostics = self.operation.metrics.polling_diagnostics()  # pylint: disable=protected-access
            raise error
        return self._result

    @contextmanager
    def _polling(self):
        try:
            with self.operation.reporting():
                yield
        except (CosmosHttpResponseError, CosmosClientTimeoutError) as error:
            error._diagnostics = self.operation.metrics.polling_diagnostics(error)  # pylint: disable=protected-access
            raise
        finally:
            if not self.finished():
                self._status = "Failed"

    def _update(self, response):
        if not self.operation.pending():
            self._result = self._deserialize(response)
            self._status = "Succeeded"


class _SyncOfferPolling(_OfferPolling, PollingMethod[ThroughputProperties]):
    def run(self) -> None:
        with self._polling():
            immediate = self._result is None
            while not self.finished():
                if not immediate:
                    time.sleep(_POLL_INTERVAL)
                immediate = False
                with self.operation.poll() as args:
                    self._update(request(*args))


class _AsyncOfferPolling(_OfferPolling, AsyncPollingMethod[ThroughputProperties]):
    async def run(self) -> None:
        with self._polling():
            immediate = self._result is None
            while not self.finished():
                if not immediate:
                    await asyncio.sleep(_POLL_INTERVAL)
                immediate = False
                with self.operation.poll() as args:
                    self._update(await request_async(*args))


class ThroughputPoller(LROPoller[ThroughputProperties]):
    """Track a throughput change without submitting it again.

    Use ``begin_replace_throughput()`` to get this poller. Keep the client open
    while it checks the offer in the background. ``status()`` returns ``InProgress``,
    ``Succeeded`` or ``Failed``. ``done()`` reports whether polling has finished.
    Neither method sends an additional request.

    ``Failed`` means the client couldn't confirm the change. The service may already
    have applied it. Check ``get_throughput()`` before submitting another change.

    ``wait(timeout=...)`` waits for completion or until the specified number of
    seconds has elapsed. ``result(timeout=...)`` returns the confirmed throughput
    or raises :class:`~azure.cosmos.exceptions.CosmosClientTimeoutError` if the
    change is still pending when the wait expires. A wait timeout does not cancel
    the change. Use ``add_done_callback()`` to run a function when polling ends.

    Save ``continuation_token()`` to resume polling after restarting the app.

    :param client: The throughput operation that reads the offer.
    :type client: OfferOperation
    :param initial_response: The submission result, or ``None`` when resuming.
    :type initial_response: Optional[~azure.cosmos.ThroughputProperties]
    :param deserialization_callback: Converts the final offer into throughput settings.
    :type deserialization_callback: callable
    :param polling_method: Checks the offer until the change finishes.
    :type polling_method: ~azure.core.polling.PollingMethod
    """

    def __init__(self, client, initial_response, deserialization_callback, polling_method):
        self._metrics = client.metrics
        super().__init__(client, initial_response, deserialization_callback, polling_method)

    def get_response_headers(self) -> Mapping[str, str]:
        """Return the latest response headers with the accumulated request charge.

        :returns: A copy of the response headers.
        :rtype: Mapping[str, str]
        """
        return self._metrics.snapshot()


class AsyncThroughputPoller(AsyncLROPoller[ThroughputProperties]):
    """Track a throughput change without submitting it again.

    Await ``begin_replace_throughput()`` to get this poller. Keep the client open
    and the event loop running while it checks the offer in the background.
    ``status()`` returns ``InProgress``, ``Succeeded`` or ``Failed``. Neither
    ``status()`` nor ``done()`` sends an additional request.

    ``Failed`` means the client couldn't confirm the change. The service may already
    have applied it. Check ``get_throughput()`` before submitting another change.

    Await ``wait()`` or ``result()`` to wait for completion. Each call has its
    own timeout. A wait timeout does not cancel the change. Save
    ``continuation_token()`` to resume polling after restarting the app.

    :param client: The throughput operation that reads the offer.
    :type client: OfferOperation
    :param initial_response: The submission result, or ``None`` when resuming.
    :type initial_response: Optional[~azure.cosmos.ThroughputProperties]
    :param deserialization_callback: Converts the final offer into throughput settings.
    :type deserialization_callback: callable
    :param polling_method: Checks the offer until the change finishes.
    :type polling_method: ~azure.core.polling.AsyncPollingMethod
    """

    def __init__(self, client, initial_response, deserialization_callback, polling_method):
        super().__init__(client, initial_response, deserialization_callback, polling_method)
        self._metrics = client.metrics
        self._task = None
        if not polling_method.finished():
            # Polling accumulates its own metrics and must not inherit the submission report.
            with detached_operation():
                self._task = asyncio.create_task(super().wait())
                self._task.add_done_callback(lambda task: None if task.cancelled() else task.exception())

    def done(self) -> bool:
        """Check whether polling has finished.

        :returns: ``True`` if polling succeeded or failed. Use ``result()`` to get the outcome.
        :rtype: bool
        """
        return self._task is None or self._task.done()

    def get_response_headers(self) -> Mapping[str, str]:
        """Return the latest response headers with the accumulated request charge.

        :returns: A copy of the response headers.
        :rtype: Mapping[str, str]
        """
        return self._metrics.snapshot()

    async def wait(self, timeout: Optional[float] = None) -> None:
        """Wait for polling to finish or for the time limit to expire.

        :param timeout: Maximum seconds to wait, or ``None`` to wait without a limit.
        :type timeout: Optional[float]
        :returns: ``None``. Check ``done()`` to see whether polling finished.
        :rtype: None
        """
        if self._task is not None:
            await asyncio.wait([self._task], timeout=timeout)
            if self._task.done():
                self._task.result()

    async def result(self, timeout: Optional[float] = None) -> ThroughputProperties:
        """Wait for the service to confirm the new throughput.

        :param timeout: Maximum seconds to wait, or ``None`` to wait without a limit.
        :type timeout: Optional[float]
        :returns: The confirmed throughput settings.
        :rtype: ~azure.cosmos.ThroughputProperties
        :raises ~azure.cosmos.exceptions.CosmosClientTimeoutError: The change is still pending
            when the wait expires. You can wait again without submitting another change.
        """
        await self.wait(timeout)
        return self.polling_method().resource()

    def add_done_callback(self, func: Callable) -> None:
        """Register a function to run when polling ends.

        :param func: A function that accepts the polling method as its only argument.
        :type func: callable
        :returns: None
        :rtype: None
        """
        if self._task is None:
            func(self.polling_method())
        else:
            self._task.add_done_callback(lambda _: func(self.polling_method()))


def throughput_operation(proxy, throughput, kwargs, *, replace=False, continuation_token=None):
    op = OfferOperation(proxy, throughput, kwargs, replace=replace, resume=continuation_token is not None)
    if continuation_token is not None:
        op.validate_scope(continuation_token)
        with op.reporting():
            properties = proxy._read(**op.nested)  # pylint: disable=protected-access
            op.resume(properties, request(*op.lookup(properties)))
        return ThroughputPoller.from_continuation_token(_SyncOfferPolling(), continuation_token, operation=op)
    with op.reporting():
        result = _start(proxy, op)
    return ThroughputPoller(op, result, op.finish, _SyncOfferPolling()) if replace else result


def _start(proxy, op):
    cached = op.cached(proxy)
    properties = cached or (
        proxy._get_properties(**op.nested) if op.container else proxy._read(**op.nested)  # pylint: disable=protected-access
    )
    for attempt in range(2):
        stale = None
        try:
            offers = request(*op.lookup(properties))
        except CosmosHttpResponseError as error:
            if attempt or not op.recoverable(error):
                raise
            stale = error
        else:
            matches = op.offers(offers)
            if matches:
                if not op.replace:
                    return op.finish(request(*op.read(matches[0])))
                return op.finish(request(*op.replacement(matches[0])))
        if attempt or not (op.container or cached):
            break
        refreshed = proxy._read(**op.nested)  # pylint: disable=protected-access
        if refreshed["_rid"] == properties["_rid"]:
            if stale:
                raise stale
            break
        properties = refreshed
    return op.missing()


async def throughput_operation_async(proxy, throughput, kwargs, *, replace=False, continuation_token=None):
    op = OfferOperation(proxy, throughput, kwargs, replace=replace, resume=continuation_token is not None)
    if continuation_token is not None:
        op.validate_scope(continuation_token)
        with op.reporting():
            properties = await proxy._read(**op.nested)  # pylint: disable=protected-access
            op.resume(properties, await request_async(*op.lookup(properties)))
        return AsyncThroughputPoller.from_continuation_token(_AsyncOfferPolling(), continuation_token, operation=op)
    with op.reporting():
        result = await _start_async(proxy, op)
    return AsyncThroughputPoller(op, result, op.finish, _AsyncOfferPolling()) if replace else result


async def _start_async(proxy, op):
    cached = op.cached(proxy)
    properties = cached or await (
        proxy._get_properties(**op.nested) if op.container else proxy._read(**op.nested)  # pylint: disable=protected-access
    )
    for attempt in range(2):
        stale = None
        try:
            offers = await request_async(*op.lookup(properties))
        except CosmosHttpResponseError as error:
            if attempt or not op.recoverable(error):
                raise
            stale = error
        else:
            matches = op.offers(offers)
            if matches:
                if not op.replace:
                    return op.finish(await request_async(*op.read(matches[0])))
                return op.finish(await request_async(*op.replacement(matches[0])))
        if attempt or not (op.container or cached):
            break
        refreshed = await proxy._read(**op.nested)  # pylint: disable=protected-access
        if refreshed["_rid"] == properties["_rid"]:
            if stale:
                raise stale
            break
        properties = refreshed
    return op.missing()


def validate_replacement_throughput(
    throughput: Union[int, ThroughputProperties],
) -> None:
    """Check the new throughput before any request is sent.

    It must be an int or ThroughputProperties, and cannot set both a manual
    value and autoscale values. ThroughputProperties must set a manual value or
    a maximum autoscale throughput; otherwise the replace would change nothing.

    :param int or azure.cosmos.ThroughputProperties throughput: Replacement manual or autoscale settings.
    :return: None.
    :rtype: None
    """
    if isinstance(throughput, bool) or not isinstance(throughput, (int, ThroughputProperties)):
        raise TypeError("throughput must be an integer or an instance of ThroughputProperties.")
    if isinstance(throughput, ThroughputProperties):
        _validate_throughput_fields(throughput)
        if throughput.offer_throughput is not None and (
            throughput.auto_scale_max_throughput is not None
            or throughput.auto_scale_increment_percent is not None
        ):
            raise ValueError(
                "Manual and autoscale throughput settings cannot be combined"
            )
        if throughput.offer_throughput is None and throughput.auto_scale_max_throughput is None:
            if throughput.auto_scale_increment_percent is not None:
                raise ValueError(
                    "auto_scale_increment_percent needs auto_scale_max_throughput. "
                    "Pass the maximum autoscale throughput with the increment percent."
                )
            raise ValueError(
                "ThroughputProperties must set offer_throughput or auto_scale_max_throughput."
            )
