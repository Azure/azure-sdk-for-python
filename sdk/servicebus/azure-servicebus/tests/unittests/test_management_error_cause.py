# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# --------------------------------------------------------------------------
"""A failed management or $cbs link pair raises its AMQP error, so the retry policy can classify it.

The tests run real sessions and links over a stub connection and play the peer's Attach and Detach frames.
"""

import asyncio
import inspect
import logging
import threading
from unittest.mock import AsyncMock, MagicMock

import pytest

from azure.servicebus._pyamqp import cbs, client, management_operation, session
from azure.servicebus._pyamqp.aio import _cbs_async, _client_async, _management_operation_async, _session_async
from azure.servicebus._pyamqp.constants import LinkState, SessionState
from azure.servicebus._pyamqp.error import AMQPConnectionError, AMQPException, ErrorCondition
from azure.servicebus._pyamqp.message import Message
from azure.servicebus._transport._pyamqp_transport import PyamqpTransport
from azure.servicebus.exceptions import ServiceBusAuthorizationError, ServiceBusConnectionError

_LOGGER = logging.getLogger(__name__)

# The error field of a Detach frame: condition, description, info.
DETACH_FORCED = [b"amqp:link:detach-forced", b"The link was idle.", None]
UNAUTHORIZED = [b"amqp:unauthorized-access", b"The token was revoked.", None]
SERVER_BUSY = [b"com.microsoft:server-busy", b"The server is busy.", None]


async def _resolve(value):
    """Await ``value`` if an async API returned it."""
    return await value if inspect.isawaitable(value) else value


def _session(asynchronous):
    connection = MagicMock(_container_id="connection", _error=None)
    if asynchronous:
        connection._process_outgoing_frame = AsyncMock()
    module = _session_async if asynchronous else session
    return module.Session(connection, 0, network_trace=False, network_trace_params={})


def _operation(amqp_session, asynchronous):
    module = _management_operation_async if asynchronous else management_operation
    return module.ManagementOperation(amqp_session)


def _classify(error):
    sb_error = PyamqpTransport.create_servicebus_exception(_LOGGER, error)
    return type(sb_error), sb_error._retryable  # pylint: disable=protected-access


def _attach_frame(link):
    # Name, handle, role, settle modes, source, target, unsettled, incomplete, initial delivery count, ...
    return [link.name.encode(), link.handle, None, None, None, [b"node"], [b"node"], None, None, 0] + [None] * 4


async def _peer_attaches(pair):
    for link in (pair._request_link, pair._response_link):
        await _resolve(link._incoming_attach(_attach_frame(link)))


async def _peer_detaches(link, error):
    await _resolve(link._incoming_detach([link.handle, True, error]))


async def _detached(pair, _):
    await _peer_attaches(pair)
    await _peer_detaches(pair._request_link, DETACH_FORCED)


async def _unauthorized(pair, _):
    await _peer_attaches(pair)
    await _peer_detaches(pair._request_link, UNAUTHORIZED)


async def _detached_while_opening(pair, _):
    await _peer_detaches(pair._request_link, UNAUTHORIZED)


async def _unauthorized_after_a_detach_without_error(pair, _):
    await _peer_attaches(pair)
    await _peer_detaches(pair._request_link, None)
    await _peer_detaches(pair._response_link, UNAUTHORIZED)


async def _connection_closed(pair, amqp_session):
    await _peer_attaches(pair)
    # A connection Close detaches the session's links first and records its error afterwards.
    await _resolve(amqp_session._set_state(SessionState.DISCARDING))
    amqp_session._connection._error = AMQPConnectionError(ErrorCondition.ConnectionCloseForced)


async def _session_discarded(pair, amqp_session):
    await _peer_attaches(pair)
    await _resolve(amqp_session._set_state(SessionState.DISCARDING))


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize(
    "peer, condition, expected",
    [
        pytest.param(_detached, ErrorCondition.LinkDetachForced, (ServiceBusConnectionError, True), id="detached"),
        pytest.param(
            _unauthorized, ErrorCondition.UnauthorizedAccess, (ServiceBusAuthorizationError, False), id="unauthorized"
        ),
        pytest.param(
            _detached_while_opening,
            ErrorCondition.UnauthorizedAccess,
            (ServiceBusAuthorizationError, False),
            id="detached-while-opening",
        ),
        pytest.param(
            _unauthorized_after_a_detach_without_error,
            ErrorCondition.UnauthorizedAccess,
            (ServiceBusAuthorizationError, False),
            id="specific-error-preferred",
        ),
        pytest.param(
            _connection_closed,
            ErrorCondition.ConnectionCloseForced,
            (ServiceBusConnectionError, True),
            id="connection-closed",
        ),
        pytest.param(
            _session_discarded, ErrorCondition.UnknownError, (ServiceBusConnectionError, True), id="no-error-recorded"
        ),
    ],
)
async def test_failed_management_link_raises_its_error(asynchronous, peer, condition, expected):
    amqp_session = _session(asynchronous)
    operation = _operation(amqp_session, asynchronous)
    await _resolve(operation.open())
    await peer(operation._mgmt_link, amqp_session)

    with pytest.raises(AMQPException) as raised:
        await _resolve(operation.ready())

    assert raised.value.condition == condition
    assert _classify(raised.value) == expected


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize(
    "detach_read, condition, expected",
    [
        pytest.param(
            False, ErrorCondition.UnknownError, (ServiceBusConnectionError, True), id="ready-between-attach-and-detach"
        ),
        pytest.param(
            True,
            ErrorCondition.UnauthorizedAccess,
            (ServiceBusAuthorizationError, False),
            id="ready-after-detach",
        ),
    ],
)
async def test_refused_management_link_raises_the_error_read_so_far(asynchronous, detach_read, condition, expected):
    """A peer refuses a link with an Attach that has no source, followed by a Detach that carries the error.

    The Attach alone fails the pair, so until the Detach is read, ``ready()`` can only raise the generic retryable
    error. Another operation listening on the same connection may read the Detach first, and then its error is known.
    """
    amqp_session = _session(asynchronous)
    operation = _operation(amqp_session, asynchronous)
    request_link = operation._mgmt_link._request_link
    await _resolve(operation.open())
    refusal = _attach_frame(request_link)
    refusal[5] = None
    await _resolve(amqp_session._incoming_attach(refusal))
    if detach_read:
        await _peer_detaches(request_link, UNAUTHORIZED)

    with pytest.raises(AMQPException) as raised:
        await _resolve(operation.ready())

    assert raised.value.condition == condition
    assert _classify(raised.value) == expected


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize("closed_by_another_request", [False, True])
async def test_pending_request_raises_the_link_error(asynchronous, closed_by_another_request):
    """Closing a failed pair, as the request that replaces it does, completes its other requests generically."""
    amqp_session = _session(asynchronous)
    operation = _operation(amqp_session, asynchronous)
    request_link = operation._mgmt_link._request_link
    await _resolve(operation.open())
    await _peer_attaches(operation._mgmt_link)
    request_link.send_transfer = AsyncMock() if asynchronous else MagicMock()
    detach = [request_link.handle, True, DETACH_FORCED]

    if asynchronous:

        async def listen(**_):
            await request_link._incoming_detach(detach)
            if closed_by_another_request:
                await operation.close()

    else:

        def listen(**_):
            request_link._incoming_detach(detach)
            if closed_by_another_request:
                operation.close()

    amqp_session._connection.listen = listen
    with pytest.raises(AMQPException) as raised:
        await _resolve(operation.execute(Message(value=b"request", application_properties={}), timeout=5))

    assert raised.value.condition == ErrorCondition.LinkDetachForced


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize(
    "opened, error, expected",
    [
        pytest.param(True, DETACH_FORCED, (ServiceBusConnectionError, True), id="detached"),
        pytest.param(False, UNAUTHORIZED, (ServiceBusAuthorizationError, False), id="detached-while-opening"),
    ],
)
async def test_failed_cbs_link_raises_instead_of_waiting_forever(asynchronous, opened, error, expected):
    module = _cbs_async if asynchronous else cbs
    authenticator = module.CBSAuthenticator(_session(asynchronous), MagicMock(), auth_timeout=0)
    await _resolve(authenticator.open())
    if opened:
        await _peer_attaches(authenticator._mgmt_link)
    await _peer_detaches(authenticator._mgmt_link._request_link, error)

    with pytest.raises(AMQPException) as raised:
        await _resolve(authenticator.handle_token())

    assert _classify(raised.value) == expected


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True])
async def test_next_request_replaces_a_failed_link_pair(asynchronous):
    """A server-busy detach doesn't close the handler, so the next request must replace the dead pair.

    The peer attaches the replacement but never answers a request, so each request fails with a read timeout after its
    link setup succeeded. A timeout isn't a link failure, so the second request reuses the replacement.
    """
    amqp_session = _session(asynchronous)
    client_cls = _client_async.AMQPClientAsync if asynchronous else client.AMQPClient
    amqp_client = client_cls.__new__(client_cls)  # Only the state mgmt_request uses.
    amqp_client._session = amqp_session
    amqp_client._connection = amqp_session._connection

    def unattached_pair():
        pair = amqp_client._mgmt_links["$management"]._mgmt_link
        return pair if pair._request_link.state == LinkState.ATTACH_SENT else None

    if asynchronous:
        amqp_client._mgmt_link_lock_async = asyncio.Lock()
        amqp_client.auth_complete_async = AsyncMock(return_value=True)

        async def listen(**_):
            pair = unattached_pair()
            if pair is None:
                raise TimeoutError("no answer")
            await _peer_attaches(pair)

    else:
        amqp_client._mgmt_link_lock = threading.Lock()
        amqp_client.auth_complete = MagicMock(return_value=True)

        def listen(**_):
            pair = unattached_pair()
            if pair is None:
                raise TimeoutError("no answer")
            for link in (pair._request_link, pair._response_link):
                link._incoming_attach(_attach_frame(link))

    amqp_session._connection.listen = listen
    failed = _operation(amqp_session, asynchronous)
    amqp_client._mgmt_links = {"$management": failed}
    await _resolve(failed.open())
    await _peer_attaches(failed._mgmt_link)
    await _peer_detaches(failed._mgmt_link._request_link, SERVER_BUSY)

    async def request():
        message = Message(value=b"request", application_properties={})
        if asynchronous:
            return await amqp_client.mgmt_request_async(message, operation=b"READ", timeout=5)
        return amqp_client.mgmt_request(message, operation=b"READ", timeout=5)

    # Reusing the failed pair would raise its server-busy error instead of waiting for a response.
    with pytest.raises(TimeoutError, match="no answer"):
        await request()
    replacement = amqp_client._mgmt_links["$management"]
    assert replacement is not failed
    assert not replacement.failed
    assert failed._mgmt_link._response_link._is_closed

    with pytest.raises(TimeoutError, match="no answer"):
        await request()
    assert amqp_client._mgmt_links["$management"] is replacement
