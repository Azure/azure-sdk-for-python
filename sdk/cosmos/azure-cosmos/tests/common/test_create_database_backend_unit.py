# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Offline tests for creating, getting-or-creating and deleting databases. No Cosmos
account is needed.

Reading a database on its own is tested in
``read_database/test_read_database_backend_unit.py``.
"""

from __future__ import annotations

import ast
import asyncio
from common.async_test_helpers import run_async
import inspect
import json
import typing
import warnings
from copy import deepcopy
from functools import partial
from types import SimpleNamespace
from unittest.mock import ANY, AsyncMock, MagicMock

import pytest
from common.database_backend_stubs import _FakeBackend, _AsyncFakeBackend, _created_response
from common.typed_requests import partition_key_header_text
from common.typed_requests import wire_headers, settings_options, settings_from_options

from azure.core import MatchConditions
from azure.core.exceptions import ServiceRequestError
from azure.core.utils import CaseInsensitiveDict

from azure.cosmos._backend.cosmos_adapter import CosmosAdapter
from azure.cosmos._backend.contracts import BackendResponse
from azure.cosmos._backend.operations import (
    OP_CREATE_DATABASE,
    OP_DELETE_DATABASE,
    OP_READ_DATABASE,
    OP_TO_BINDING_FUNCTION_NAME,
)
from azure.cosmos._constants import _Constants as Constants
from azure.cosmos._cosmos_responses import CosmosDict
from azure.cosmos._helpers._request_database import (
    build_create_database_prepared,
    build_delete_database_prepared,
    build_read_database_prepared,
)
from azure.cosmos._helpers._database_operations import DatabaseHelper
from azure.cosmos._helpers._client_context import CosmosClientContext, ClientOperationDefaults
from azure.cosmos.aio._backend.cosmos_adapter import AsyncCosmosAdapter
from azure.cosmos.aio._cosmos_client import CosmosClient as AsyncCosmosClient
from azure.cosmos.aio._database import DatabaseProxy as AsyncDatabaseProxy
from azure.cosmos.aio._helpers._database_operations import AsyncDatabaseHelper
from azure.cosmos.cosmos_client import CosmosClient
from azure.cosmos.database import DatabaseProxy
from azure.cosmos.exceptions import CosmosHttpResponseError, CosmosResourceExistsError, CosmosResourceNotFoundError
from azure.cosmos.offer import ThroughputProperties


def test_create_database_is_registered_as_single_response_operation_rust():
    """Create database is mapped to its own lower-level ``create_database`` call."""
    assert OP_TO_BINDING_FUNCTION_NAME[OP_CREATE_DATABASE] == "create_database"


def test_create_database_if_not_exists_has_no_lower_level_call_rust():
    """Get-or-create has no lower-level call of its own. The SDK builds it from a read
    and a create, and the read is mapped to ``read_database``.
    """
    assert "create_database_if_not_exists" not in OP_TO_BINDING_FUNCTION_NAME
    assert OP_TO_BINDING_FUNCTION_NAME[OP_READ_DATABASE] == "read_database"


@pytest.mark.parametrize("autoscale_mode", [False, True])
def test_create_database_prepared_request_preserves_body_and_options_rust(autoscale_mode):
    """The create request carries the database body and every option that was set.

    It has no container link and no partition key, because databases belong to the
    account. It carries either fixed throughput or autoscale settings, plus the
    throughput bucket, custom headers and timeout.
    """
    autoscale = '{"maxThroughput":4000}'
    prepared = build_create_database_prepared(
        {"id": "db1"},
        {
            **({"autoUpgradePolicy": autoscale} if autoscale_mode else {"offerThroughput": 400}),
            "throughputBucket": 7,
            "initialHeaders": {"x-custom": "value"},
        },
        kwargs={"timeout": 3.5},
    )

    assert prepared.op == OP_CREATE_DATABASE
    assert prepared.container_link == ""
    assert partition_key_header_text(prepared) == "[]"
    assert json.loads(prepared.body_bytes) == {"id": "db1"}
    if autoscale_mode:
        assert wire_headers(prepared)["x-ms-cosmos-offer-autopilot-settings"] == autoscale
        assert "x-ms-offer-throughput" not in wire_headers(prepared)
    else:
        assert wire_headers(prepared)["x-ms-offer-throughput"] == '400'
        assert "x-ms-cosmos-offer-autopilot-settings" not in wire_headers(prepared)
    assert wire_headers(prepared)["x-ms-cosmos-throughput-bucket"] == '7'
    assert all(wire_headers(prepared).get(key.lower()) == str(value) for key, value in ({"x-custom": "value"}).items())
    assert settings_options(prepared)["timeout_seconds"] == 3.5


@pytest.mark.parametrize(
    "database,error_message",
    [
        ({"id": "bad/"}, "Id contains illegal chars."),
        ({"id": "bad "}, "Id ends with a space or newline."),
        ({"id": 1}, "Id type must be a string."),
    ],
)
def test_create_database_request_rejects_a_bad_id_rust(database, error_message):
    """A bad database ID is rejected while the request is built, before anything is
    sent.

    Three cases are covered: illegal characters, a trailing space, and an ID that is
    not a string.
    """
    with pytest.raises((TypeError, ValueError), match=error_message):
        build_create_database_prepared(database, {})


def test_sync_helper_creates_database_and_returns_response_rust():
    """The sync helper sends the create, returns the new database, saves the response
    headers on the connection, and calls ``response_hook`` once with the headers and
    the new database.
    """
    connection = SimpleNamespace(last_response_headers={})
    adapter = _FakeBackend()
    hooks = []

    result = DatabaseHelper(CosmosClientContext(adapter, response_state=connection)).create_database(
        {"id": "db1"},
        {"offerThroughput": 400},
        response_hook=lambda headers, body: hooks.append((headers, body)),
    )

    assert result["id"] == "db1"
    assert adapter.prepared.op == OP_CREATE_DATABASE
    assert wire_headers(adapter.prepared)["x-ms-offer-throughput"] == '400'
    assert connection.last_response_headers["x-ms-request-charge"] == "5.25"
    assert hooks[0][1] == {"id": "db1", "_rid": "rid1"}


def test_sync_helper_maps_conflict_to_resource_exists_rust():
    """A 409 (the database ID is already taken) raises ``CosmosResourceExistsError``,
    and ``response_hook`` is not called.
    """
    adapter = _FakeBackend(
        BackendResponse(
            status_code=409,
            headers=CaseInsensitiveDict({"x-ms-substatus": "0"}),
            body=b'{"message":"database exists"}',
        )
    )
    hook_calls = []
    with pytest.raises(CosmosResourceExistsError):
        DatabaseHelper(CosmosClientContext(adapter)).create_database(
            {"id": "db1"},
            {},
            response_hook=lambda headers, body: hook_calls.append((headers, body)),
        )
    assert hook_calls == []


def test_sync_if_not_exists_returns_existing_database_with_one_read_rust():
    """When the database already exists, get-or-create sends only a read and returns
    its result.

    ``response_hook`` gets the read's headers and body.
    """
    connection = SimpleNamespace(
        last_response_headers={"x-ms-request-charge": "1.0"},
    )
    adapter = _FakeBackend(
        BackendResponse(
            status_code=200,
            headers=CaseInsensitiveDict({"x-ms-request-charge": "1.0"}),
            body=b'{"id":"db1","_rid":"existing"}',
        )
    )
    hooks = []

    result = DatabaseHelper(CosmosClientContext(adapter, response_state=connection)).create_database_if_not_exists(
        {"id": "db1"},
        {"offerThroughput": 400},
        response_hook=lambda headers, body: hooks.append((headers, body)),
    )

    assert result["_rid"] == "existing"
    assert [request.op for request in adapter.prepared_requests] == [OP_READ_DATABASE]
    assert hooks == [
        (
            {"x-ms-request-charge": "1.0"},
            {"id": "db1", "_rid": "existing"},
        )
    ]


def test_sync_if_not_exists_creates_after_not_found_rust():
    """When the read returns 404, get-or-create sends a create.

    ``offerThroughput`` is sent only on the create, because it only applies when a
    database is made. ``throughputBucket`` is sent on both. ``response_hook`` is
    called once, with the create's response. The connection methods are not used.
    """
    connection = SimpleNamespace(
        last_response_headers={},
    )
    adapter = _FakeBackend(
        responses=[
            BackendResponse(
                status_code=404,
                headers=CaseInsensitiveDict({"x-ms-request-charge": "1.0"}),
                body=b'{"message":"missing"}',
            ),
            _created_response(),
        ]
    )
    hook_calls = []

    result = DatabaseHelper(CosmosClientContext(adapter, response_state=connection)).create_database_if_not_exists(
        {"id": "db1"},
        {"offerThroughput": 400, "throughputBucket": 7},
        response_hook=lambda headers, body: hook_calls.append((headers, body)),
    )

    assert result["_rid"] == "rid1"
    assert [request.op for request in adapter.prepared_requests] == [
        OP_READ_DATABASE,
        OP_CREATE_DATABASE,
    ]
    assert adapter.prepared_requests[0].settings.resource.offer_throughput is None
    assert "x-ms-offer-throughput" not in wire_headers(adapter.prepared_requests[0])
    assert adapter.prepared_requests[0].settings.throughput_bucket == 7
    assert adapter.prepared_requests[1].settings.resource.offer_throughput == 400
    assert wire_headers(adapter.prepared_requests[1])["x-ms-offer-throughput"] == "400"
    assert hook_calls == [
        (
            {"x-ms-request-charge": "5.25"},
            {"id": "db1", "_rid": "rid1"},
        )
    ]


def test_sync_if_not_exists_reads_again_after_create_conflict_rust():
    """When another caller creates the database first, the create returns 409. Get-or-
    create then reads the database again and returns it.

    The requests sent are read, create, read.
    """
    connection = SimpleNamespace(
        last_response_headers={},
    )
    adapter = _FakeBackend(
        responses=[
            BackendResponse(
                status_code=404,
                headers=CaseInsensitiveDict({}),
                body=b'{"message":"missing"}',
            ),
            BackendResponse(
                status_code=409,
                headers=CaseInsensitiveDict({"x-ms-substatus": "0"}),
                body=b'{"message":"database exists"}',
            ),
            BackendResponse(
                status_code=200,
                headers=CaseInsensitiveDict({"x-ms-request-charge": "1.0"}),
                body=b'{"id":"db1","_rid":"winner"}',
            ),
        ]
    )

    result = DatabaseHelper(CosmosClientContext(adapter, response_state=connection)).create_database_if_not_exists(
        {"id": "db1"},
        {"offerThroughput": 400},
    )

    assert result["_rid"] == "winner"
    assert [request.op for request in adapter.prepared_requests] == [
        OP_READ_DATABASE,
        OP_CREATE_DATABASE,
        OP_READ_DATABASE,
    ]


def test_async_helper_creates_database_and_calls_hook_rust():
    """The async helper sends the create with the throughput bucket header and returns
    the new database.

    ``response_hook`` is called once with the headers and the new database.
    """
    async def run():
        connection = SimpleNamespace(last_response_headers={})
        adapter = _AsyncFakeBackend()
        hook_calls = []
        result = await AsyncDatabaseHelper(CosmosClientContext(adapter, response_state=connection)).create_database(
            {"id": "db1"},
            {"throughputBucket": 9},
            response_hook=lambda headers, body: hook_calls.append((headers, body)),
        )
        assert result["id"] == "db1"
        assert wire_headers(adapter.prepared)["x-ms-cosmos-throughput-bucket"] == '9'
        assert hook_calls == [
            (
                {"x-ms-request-charge": "5.25"},
                {"id": "db1", "_rid": "rid1"},
            )
        ]

    asyncio.run(run())


def test_async_helper_does_not_call_response_hook_on_failure_rust():
    """A failed create does not call ``response_hook``.

    A 409 means the database was not created, so there are no new database
    properties to pass to the hook.
    """
    async def run():
        adapter = _AsyncFakeBackend(
            BackendResponse(
                status_code=409,
                headers=CaseInsensitiveDict({"x-ms-substatus": "0"}),
                body=b'{"message":"database exists"}',
            )
        )
        hook_calls = []

        with pytest.raises(CosmosResourceExistsError):
            await AsyncDatabaseHelper(CosmosClientContext(adapter)).create_database(
                {"id": "db1"},
                {},
                response_hook=lambda headers, body: hook_calls.append(
                    (headers, body)
                ),
            )

        assert hook_calls == []

    asyncio.run(run())


def test_sync_public_create_database_returns_proxy_and_properties_rust():
    """With ``return_properties=True``, the public sync ``create_database`` returns the
    ``DatabaseProxy`` and the new database's properties.

    The proxy shares the client's inference client, and ``response_hook`` gets the
    new database.
    """
    client = object.__new__(CosmosClient)
    client._response_state = SimpleNamespace(last_response_headers={})
    client._inference_client = MagicMock()
    client._adapter = _FakeBackend()
    from azure.cosmos._helpers._client_context import CosmosClientContext
    client._client_context = CosmosClientContext(client._adapter)
    hook_calls = []

    proxy, properties = client.create_database(
        "db1",
        offer_throughput=400,
        return_properties=True,
        response_hook=lambda headers, body: hook_calls.append((headers, body)),
    )

    assert proxy.id == "db1"
    assert proxy._inference_client is client._inference_client
    assert properties["_rid"] == "rid1"
    assert hook_calls[0][1]["id"] == "db1"


def test_sync_public_create_database_preserves_zero_autoscale_increment_rust():
    """An autoscale increment percent of ``0`` is sent as ``0``, not dropped as if it
    were unset.
    """
    client = object.__new__(CosmosClient)
    client._response_state = SimpleNamespace(last_response_headers={})
    client._inference_client = None
    adapter = _FakeBackend()
    client._adapter = adapter
    from azure.cosmos._helpers._client_context import CosmosClientContext
    client._client_context = CosmosClientContext(adapter)

    client.create_database(
        "db1",
        offer_throughput=ThroughputProperties(
            auto_scale_max_throughput=4000,
            auto_scale_increment_percent=0,
        ),
    )

    policy = json.loads(wire_headers(adapter.prepared)["x-ms-cosmos-offer-autopilot-settings"])
    assert policy["maxThroughput"] == 4000
    assert policy["autoUpgradePolicy"]["throughputPolicy"]["incrementPercent"] == 0


def test_async_public_create_database_returns_proxy_and_properties_rust():
    """Async version of the test above: the public async ``create_database`` returns
    the proxy and the new database's properties, and ``response_hook`` gets the
    headers and the new database.
    """
    async def run():
        client = object.__new__(AsyncCosmosClient)
        client._response_state = SimpleNamespace(last_response_headers={})
        client._inference_client = MagicMock()
        client._adapter = _AsyncFakeBackend()
        from azure.cosmos._helpers._client_context import CosmosClientContext
        client._client_context = CosmosClientContext(client._adapter)
        hook_calls = []

        proxy, properties = await client.create_database(
            "db1",
            throughput_bucket=9,
            return_properties=True,
            response_hook=lambda headers, body: hook_calls.append((headers, body)),
        )

        assert proxy.id == "db1"
        assert proxy._inference_client is client._inference_client
        assert properties["_rid"] == "rid1"
        assert hook_calls == [
            (
                {"x-ms-request-charge": "5.25"},
                {"id": "db1", "_rid": "rid1"},
            )
        ]

    asyncio.run(run())


def test_public_create_database_if_not_exists_returns_final_properties_sync_and_async_rust():
    """With ``return_properties=True``, the public sync and async
    ``create_database_if_not_exists`` return the ``DatabaseProxy`` and the database
    properties.

    The database already exists, so only a read is sent.
    """
    sync_client = object.__new__(CosmosClient)
    sync_client._inference_client = MagicMock()
    sync_client._response_state = SimpleNamespace(
        last_response_headers={},
    )
    sync_adapter = _FakeBackend(
        BackendResponse(
            status_code=200,
            headers=CaseInsensitiveDict({}),
            body=b'{"id":"db1","_rid":"existing"}',
        )
    )
    sync_client._adapter = sync_adapter
    from azure.cosmos._helpers._client_context import CosmosClientContext
    sync_client._client_context = CosmosClientContext(sync_adapter)

    proxy, properties = sync_client.create_database_if_not_exists(
        "db1",
        return_properties=True,
    )
    assert proxy.id == "db1"
    assert proxy._inference_client is sync_client._inference_client
    assert properties["_rid"] == "existing"
    assert sync_adapter.prepared.op == OP_READ_DATABASE

    async def run():
        async_client = object.__new__(AsyncCosmosClient)
        async_client._inference_client = MagicMock()
        async_client._response_state = SimpleNamespace(
            last_response_headers={},
        )
        async_adapter = _AsyncFakeBackend(
            BackendResponse(
                status_code=200,
                headers=CaseInsensitiveDict({}),
                body=b'{"id":"db1","_rid":"existing"}',
            )
        )
        async_client._adapter = async_adapter
        async_client._client_context = CosmosClientContext(async_adapter)
        async_proxy, async_properties = await async_client.create_database_if_not_exists(
            "db1",
            return_properties=True,
        )
        assert async_proxy.id == "db1"
        assert async_proxy._inference_client is async_client._inference_client
        assert async_properties["_rid"] == "existing"
        assert async_adapter.prepared.op == OP_READ_DATABASE

    asyncio.run(run())


@pytest.fixture(params=[False, True], ids=["sync", "aio"])
def create_database_client(request):
    """A client with a fake connection layer, once sync and once async. It is built
    without running its constructor, so no account is needed.
    """
    client_type = AsyncCosmosClient if request.param else CosmosClient
    client = object.__new__(client_type)
    client._inference_client = MagicMock()
    client._response_state = SimpleNamespace(
        last_response_headers={},
    )
    client._adapter = _AsyncFakeBackend() if request.param else _FakeBackend()
    from azure.cosmos._helpers._client_context import CosmosClientContext
    client._client_context = CosmosClientContext(client._adapter)
    return client


@pytest.mark.parametrize("kwargs", [
    {"no_response": True}, {"no_response": False}, {"no_response": None},
    {"max_item_count": 5}, {"max_item_count": None},
    {"request_options": {"responsePayloadOnWriteDisabled": False}},
    {"request_options": {"maxItemCount": 5}},
    {"feed_options": {"max_item_count": 5}},
    {"request_options": {}, "feed_options": {"no_response": True}},
    {"request_options": {"maxItemCount": None}, "feed_options": {}},
])
def test_database_read_rejects_page_and_write_reply_options_rust(create_database_client, kwargs):
    """``DatabaseProxy.read`` rejects ``no_response`` and ``max_item_count`` for every
    value, as a keyword or inside either options dictionary. It reads one database's
    properties, so there is no page to size and no write reply to skip. Nothing is
    sent and the caller's dictionaries are not changed.
    """
    original = deepcopy(kwargs)
    proxy = create_database_client.get_database_client("db1")
    with pytest.raises(TypeError, match=r"^DatabaseProxy\.read\(\) does not support the '(no_response|max_item_count)' option"):
        result = proxy.read(**kwargs)
        if inspect.isawaitable(result):
            run_async(result)
    assert kwargs == original
    assert create_database_client._adapter.prepared_requests == []


@pytest.fixture(name="real_adapter_client")
def real_adapter_client_fixture(create_database_client):  # pylint: disable=redefined-outer-name
    """The same client, but using the SDK's real request adapter. Tests replace only
    the first-use client setup and the low-level create call.
    """
    from dataclasses import replace

    from azure.cosmos._backend.binding_adapter import BindingAdapter
    from azure.cosmos.aio._backend.binding_adapter import AsyncBindingAdapter

    client = create_database_client
    adapter_type = AsyncBindingAdapter if isinstance(client, AsyncCosmosClient) else BindingAdapter
    adapter = adapter_type("https://example.documents.azure.com", master_key="unused")
    client._adapter = adapter
    client._client_context = replace(client._client_context, adapter=adapter)
    try:
        yield client
    finally:
        result = adapter.close()
        if inspect.isawaitable(result):
            asyncio.run(result)


def _call_create_database(client, *args, method_name="create_database", **kwargs):
    """Call a create method on the client and wait for it if the client is async.

    ``method_name`` lets the same helper drive either ``create_database`` or
    ``create_database_if_not_exists``.
    """
    result = getattr(client, method_name)(*args, **kwargs)
    return run_async(result) if inspect.isawaitable(result) else result


@pytest.mark.parametrize("method_name", ["create_database", "create_database_if_not_exists"])
def test_create_database_rejects_hedging_rust(create_database_client, method_name):
    """Hedging applies only to item reads and queries, so ``availability_strategy=True``
    raises ``TypeError`` and no request is sent. None and False mean "not set" and
    are accepted, as is ``retry_write=None``.
    """
    client = create_database_client
    with pytest.raises(TypeError, match="availability_strategy applies only to item reads and queries"):
        _call_create_database(client, "db1", method_name=method_name, availability_strategy=True)
    assert not client._adapter.prepared_requests
    for value in (None, False):
        _call_create_database(client, "db1", method_name=method_name, availability_strategy=value)
        assert client._adapter.prepared_requests[-1].settings.hedging is None
    _call_create_database(client, "db1", method_name=method_name, retry_write=None)
    request_options = {"retry_write": None, "availabilityStrategy": False}
    _call_create_database(client, "db1", method_name=method_name, request_options=request_options)
    assert request_options == {"retry_write": None, "availabilityStrategy": False}


@pytest.mark.parametrize("method_name", ["create_database", "create_database_if_not_exists"])
@pytest.mark.parametrize("options,name", [
    ({"request_options": {"sessionToken": "unused"}}, "sessionToken"),
    ({"request_options": {"sessionToken": None}}, "sessionToken"),
    ({"feed_options": {"sessionToken": ""}}, "sessionToken"),
    ({"request_options": {}, "feed_options": {"sessionToken": None}}, "sessionToken"),
    ({"request_options": {"session_token": None}}, "session_token"),
    ({"feed_options": {"session_token": False}}, "session_token"),
    ({"request_options": {"operationStartTime": 123}}, "operationStartTime"),
    ({"request_options": {"unknown_setting": None}}, "unknown_setting"),
    ({"request_options": {"accessCondition": {"type": "IfMatch", "condition": "*"}}}, "accessCondition"),
    ({"if_match": False}, "if_match"),
    ({"if_none_match": ""}, "if_none_match"),
    *[({"initial_headers": {name: "unused"}}, name) for name in (
        "if-match", "x-ms-session-token", "x-ms-documentdb-populatequerymetrics",
    )],
    ({"feed_options": {"initialHeaders": {"IF-NONE-MATCH": None}}}, "if-none-match"),
])
def test_create_rejects_unsupported_options_before_sending_rust(
    create_database_client, method_name, options, name,
):
    """Options that create calls do not support raise a ``TypeError`` that names the
    option, even when the value is ``None`` or empty. Nothing is sent, the hook is
    not called and the caller's options are not changed.
    """
    client = create_database_client
    original = deepcopy(options)
    hook = MagicMock()
    with pytest.raises(TypeError, match=rf"{method_name}\(\).*'{name}'"):
        _call_create_database(client, "db1", method_name=method_name, response_hook=hook, **options)
    assert options == original
    assert not client._adapter.prepared_requests
    hook.assert_not_called()


@pytest.mark.parametrize("method_name", ["create_database", "create_database_if_not_exists"])
@pytest.mark.parametrize("options", [{"misspelled_setting": None}, {"retry_writes": True}])
def test_create_rejects_unknown_keywords_before_sending_rust(
    create_database_client, method_name, options,  # pylint: disable=redefined-outer-name
):
    """A misspelled or unknown keyword raises a ``TypeError`` that names it. Nothing
    is sent and the hook is not called.
    """
    client = create_database_client
    hook = MagicMock()
    name = next(iter(options))
    with pytest.raises(TypeError, match=rf"{method_name}\(\).*unexpected keyword.*'{name}'"):
        _call_create_database(client, "db1", method_name=method_name, response_hook=hook, **options)
    assert client._adapter.prepared_requests == []
    hook.assert_not_called()


@pytest.mark.parametrize("method_name", ["create_database", "create_database_if_not_exists"])
@pytest.mark.parametrize("mapping_name", [None, "request_options", "feed_options"])
@pytest.mark.parametrize("name,value,guidance", [
    ("retry_total", 0, "retry_throttle_total"),
    ("retry_backoff_max", 0, "throttle_retry_wait_threshold_seconds"),
    ("proxy", None, "ConnectionPoolOptions.proxy_allowed"),
    ("stream", False, "Remove these options"),
    ("retry_connect", 0, "Remove these options"),
])
def test_create_rejects_transport_options_with_guidance_rust(
    create_database_client, method_name, mapping_name, name, value, guidance,
):
    """Transport options such as ``retry_total`` and ``proxy`` cannot be set per
    call. The ``TypeError`` names the option and says what to use instead, or to
    remove it. Nothing is sent.
    """
    client = create_database_client
    setting = {name: value}
    options = {mapping_name: setting} if mapping_name is not None else setting
    hook = MagicMock()
    with pytest.raises(TypeError, match=rf"{method_name}\(\).*'{name}'") as raised:
        _call_create_database(client, "db1", method_name=method_name, response_hook=hook, **options)
    assert guidance in str(raised.value)
    assert setting == {name: value}
    assert client._adapter.prepared_requests == []
    hook.assert_not_called()


@pytest.mark.parametrize("method_name", ["create_database", "create_database_if_not_exists"])
@pytest.mark.parametrize("mapping_name", [None, "request_options", "feed_options"])
@pytest.mark.parametrize("setting_name,value,guidance", [
    ("connection_timeout", None, "CosmosRuntime"),
    ("connection_timeout", 1, "CosmosRuntime"),
    ("retry_write", False, "write failures"),
    ("retry_write", 0, "write failures"),
    ("retry_write", True, "write failures"),
    ("retry_write", 2, "write failures"),
])
def test_create_rejects_connection_timeout_and_retry_write_before_sending_rust(
    create_database_client,  # pylint: disable=redefined-outer-name
    method_name, mapping_name, setting_name, value, guidance,
):
    """``connection_timeout`` cannot be set per call, for any value, and its error
    points to ``CosmosRuntime``. ``retry_write`` is rejected for any value other
    than None, because the SDK chooses which write failures to retry. Nothing is
    sent and the hook is not called.
    """
    client = create_database_client
    setting = {setting_name: value}
    options = {mapping_name: setting} if mapping_name is not None else setting
    hook = MagicMock()
    message = (
        rf"{method_name}.*{setting_name}.*{guidance}" if setting_name == "connection_timeout"
        else rf"{setting_name} is not supported.*{guidance}"
    )
    with pytest.raises(TypeError, match=message):
        _call_create_database(client, "db1", method_name=method_name, response_hook=hook, **options)
    assert setting == {setting_name: value}
    assert client._adapter.prepared_requests == []
    hook.assert_not_called()


@pytest.mark.parametrize("method_name", ["create_database", "create_database_if_not_exists"])
@pytest.mark.parametrize("mapping_name,setting_name", [
    (None, "no_response"),
    ("request_options", "responsePayloadOnWriteDisabled"),
    ("feed_options", "responsePayloadOnWriteDisabled"),
    ("request_options", "no_response"),
    ("feed_options", "no_response"),
])
@pytest.mark.parametrize("value", [True, False, None])
def test_create_rejects_no_response_before_sending_rust(
    create_database_client,  # pylint: disable=redefined-outer-name
    method_name, mapping_name, setting_name, value,
):
    """``no_response``, or its raw option name, is refused for any value, because a
    create must return the full database properties.
    """
    client = create_database_client
    setting = {setting_name: value}
    options = {mapping_name: setting} if mapping_name is not None else setting
    hook = MagicMock()
    with pytest.raises(TypeError, match=rf"{method_name}.*no_response.*database properties"):
        _call_create_database(client, "db1", method_name=method_name, response_hook=hook, **options)
    assert setting == {setting_name: value}
    assert client._adapter.prepared_requests == []
    hook.assert_not_called()


@pytest.mark.parametrize("method_name", ["create_database", "create_database_if_not_exists"])
@pytest.mark.parametrize("options", [
    {"initial_headers": {"Prefer": "return=minimal"}},
    {"initial_headers": {"pReFeR": "return=representation"}},
    {"initial_headers": {"prefer": None}},
    {"request_options": {"initialHeaders": {"PREFER": "return=minimal"}}},
    {"feed_options": {"initialHeaders": {"prefer": "return=minimal"}}},
    {"request_options": {"PrEfEr": "return=minimal"}},
    {"feed_options": {"prefer": "return=minimal"}},
])
def test_create_rejects_prefer_before_sending_rust(
    create_database_client, method_name, options,  # pylint: disable=redefined-outer-name
):
    """A ``Prefer`` header is refused in any letter case and from any input, because
    a create must return the full database properties.
    """
    client = create_database_client
    hook = MagicMock()
    with pytest.raises(TypeError, match=rf"{method_name}.*Prefer.*database properties"):
        _call_create_database(client, "db1", method_name=method_name, response_hook=hook, **options)
    assert client._adapter.prepared_requests == []
    hook.assert_not_called()


@pytest.mark.parametrize("method_name,statuses", [
    ("create_database", [201]),
    ("create_database_if_not_exists", [200]),
    ("create_database_if_not_exists", [404, 201]),
    ("create_database_if_not_exists", [404, 409, 200]),
])
@pytest.mark.parametrize("mapping_name", [None, "request_options", "feed_options"])
def test_create_keeps_caller_headers_unchanged_rust(
    create_database_client, method_name, statuses, mapping_name,  # pylint: disable=redefined-outer-name
):
    """Headers the caller sets, including standard ones such as ``User-Agent`` and
    ``Authorization``, are kept exactly as given on every request of the call (one
    to three requests).
    """
    client = create_database_client
    client._adapter.responses = _get_or_create_responses(statuses)
    headers = {
        "Accept": "application/x-test",
        "Cache-Control": "max-age=123",
        "User-Agent": "test-override",
        "X-MS-VERSION": "1900-01-01",
        "x-ms-client-id": "test-client",
        "x-ms-cosmos-sdk-supportedcapabilities": "0",
        "Authorization": "not-a-valid-credential",
        "x-ms-date": "Thu, 01 Jan 1970 00:00:00 GMT",
        "X-Application": "database-tests",
    }
    options = {mapping_name: {"initialHeaders": headers}} if mapping_name else {"initial_headers": headers}
    database, properties = _call_create_database(
        client, "db1", method_name=method_name, return_properties=True, **options,
    )
    assert database.id == properties["id"] == "db1"
    assert len(client._adapter.prepared_requests) == len(statuses)
    for prepared in client._adapter.prepared_requests:
        assert dict(prepared.headers) == {name.lower(): value for name, value in headers.items()}
        assert prepared.settings.no_response is None


@pytest.mark.parametrize("method_name", ["create_database", "create_database_if_not_exists"])
@pytest.mark.parametrize("mapping_name", [None, "request_options", "feed_options"])
@pytest.mark.parametrize("keyword_name,option_name,value", [
    ("max_item_count", "maxItemCount", 5),
    ("max_item_count", "maxItemCount", None),
    ("max_item_count", "maxItemCount", False),
    ("max_item_count", "maxItemCount", 0),
    ("populate_query_metrics", "populateQueryMetrics", True),
    ("populate_query_metrics", "populateQueryMetrics", None),
    ("populate_query_metrics", "populateQueryMetrics", False),
    ("populate_index_metrics", "populateIndexMetrics", True),
    ("populate_query_advice", "populateQueryAdvice", True),
    ("enable_cross_partition_query", "enableCrossPartitionQuery", False),
    ("enable_scan_in_query", "enableScanInQuery", False),
    ("continuation", "continuation", "token"),
    ("continuation_token_limit", "responseContinuationTokenLimitInKb", 1),
    ("is_query_plan_request", "isQueryPlanRequest", False),
    ("supported_query_features", "supportedQueryFeatures", "Aggregate"),
    ("query_version", "queryVersion", "1.0"),
])
def test_create_rejects_query_options_before_sending_rust(
    create_database_client,  # pylint: disable=redefined-outer-name
    method_name, mapping_name, keyword_name, option_name, value,
):
    """Query and paging options such as ``max_item_count`` and ``continuation`` do
    not apply to creating a database, so they raise a ``TypeError``.
    """
    client = create_database_client
    name = option_name if mapping_name is not None else keyword_name
    setting = {name: value}
    options = {mapping_name: setting} if mapping_name is not None else setting
    hook = MagicMock()
    with pytest.raises(TypeError, match=rf"{method_name}.*({keyword_name}|{option_name})"):
        _call_create_database(client, "db1", method_name=method_name, response_hook=hook, **options)
    assert setting == {name: value}
    assert client._adapter.prepared_requests == []
    hook.assert_not_called()


@pytest.mark.parametrize("timeout", [0.25, 0, -1, True, "5", float("nan"), float("inf"), 2**64])
@pytest.mark.parametrize("nested", [False, True])
def test_create_rejects_invalid_timeout_before_sending_rust(create_database_client, timeout, nested):
    """A timeout must be a number of seconds from 1 up to, but not including, 2**64.
    Booleans and strings are the wrong type, so they raise ``TypeError``. Values
    under one second, zero, negatives, NaN, infinity and 2**64 raise ``ValueError``.
    This holds whether the timeout is passed as ``timeout`` or inside
    ``request_options``. Nothing is prepared.
    """
    options = {"request_options": {"timeout": timeout}} if nested else {"timeout": timeout}
    error = TypeError if isinstance(timeout, (bool, str)) else ValueError
    with pytest.raises(error, match="timeout"):
        _call_create_database(create_database_client, "db1", **options)
    assert not create_database_client._adapter.prepared_requests


@pytest.mark.parametrize("throughput", [
    ThroughputProperties(offer_throughput=400, auto_scale_max_throughput=4000),
    ThroughputProperties(offer_throughput=0, auto_scale_max_throughput=4000),
    ThroughputProperties(auto_scale_increment_percent=0),
    ThroughputProperties(auto_scale_increment_percent=10),
    ThroughputProperties(),
])
def test_create_rejects_invalid_throughput_choice_rust(create_database_client, throughput):
    """A ``ThroughputProperties`` that does not describe one clear choice raises
    ``ValueError``. That covers fixed and autoscale together (even with a fixed
    value of zero), an autoscale increment with no autoscale maximum, and an empty
    object. Nothing is prepared.
    """
    with pytest.raises(ValueError):
        _call_create_database(create_database_client, "db1", offer_throughput=throughput)
    assert not create_database_client._adapter.prepared_requests


@pytest.mark.parametrize("options", [
    {"request_options": {"offerThroughput": 400, "autoUpgradePolicy": '{"maxThroughput":4000}'}},
    {"offer_throughput": 400, "initial_headers": {
        "x-ms-cosmos-offer-autopilot-settings": '{"maxThroughput":4000}',
    }},
    {"initial_headers": {
        "x-ms-offer-throughput": "400",
        "x-ms-cosmos-offer-autopilot-settings": '{"maxThroughput":4000}',
    }},
])
def test_create_rejects_mixed_throughput_from_different_inputs_rust(create_database_client, options):
    """Fixed and autoscale throughput together raise ``ValueError``, even when they
    come from different inputs: raw request options, the ``offer_throughput``
    argument plus a header, or two headers.
    """
    with pytest.raises(ValueError, match="not both"):
        _call_create_database(create_database_client, "db1", **options)
    assert not create_database_client._adapter.prepared_requests


def test_create_does_not_change_or_reuse_caller_options_rust(create_database_client):
    """The caller's options dictionary is used for two creates, the first with
    throughput and the second without. Afterwards it is unchanged, only the first
    request has the throughput header, and editing the dictionary later does not
    change a request that was already built.
    """
    from copy import deepcopy
    client = create_database_client
    options = {"initialHeaders": {"x-trace-id": "original"}}
    original = deepcopy(options)
    _call_create_database(client, "db1", request_options=options, offer_throughput=400)
    _call_create_database(client, "db1", request_options=options)
    assert options == original
    first, second = client._adapter.prepared_requests
    assert wire_headers(first)["x-ms-offer-throughput"] == "400"
    assert "x-ms-offer-throughput" not in wire_headers(second)
    assert "operationStartTime" not in options
    options["initialHeaders"]["x-trace-id"] = "later"
    assert wire_headers(first)["x-trace-id"] == "original"


def test_create_offer_throughput_replaces_autoscale_in_raw_options_rust(create_database_client):
    """The ``offer_throughput`` argument wins over an autoscale setting in raw
    options. Only the fixed throughput header is sent, not both.
    """
    _call_create_database(create_database_client, "db1", offer_throughput=400,
                          request_options={"autoUpgradePolicy": '{"maxThroughput":4000}'})
    headers = wire_headers(create_database_client._adapter.prepared)
    assert headers["x-ms-offer-throughput"] == "400"
    assert "x-ms-cosmos-offer-autopilot-settings" not in headers


def test_create_hook_changes_do_not_affect_result_rust(create_database_client):
    """The response hook gets its own copy of the headers and properties.

    The hook here is falsey but callable, so it must still run. It edits the
    headers, a top-level field, a nested field and the properties' headers. None of
    these edits change the returned result or the client's last response headers.
    The nested edit shows the copy is deep, not shallow.
    """
    client = create_database_client
    client._adapter.responses = [BackendResponse(
        status_code=201, headers={"x-ms-activity-id": "own"},
        body=b'{"id":"db1","nested":{"value":"original"}}',
    )]
    calls = []

    class Hook:
        def __bool__(self):
            return False

        def __call__(self, headers, properties):
            calls.append((dict(headers), dict(properties)))
            headers["x-ms-activity-id"] = "edited"
            properties["id"] = "edited"
            properties["nested"]["value"] = "edited"
            properties.get_response_headers()["x-ms-activity-id"] = "edited"

    proxy, result = _call_create_database(client, "db1", return_properties=True, response_hook=Hook())
    assert len(calls) == 1
    assert proxy.id == "db1"
    assert result["nested"]["value"] == "original"
    assert result.get_response_headers()["x-ms-activity-id"] == "own"
    assert client._client_context.response_state.last_response_headers["x-ms-activity-id"] == "own"


def test_create_hook_gets_headers_from_its_own_call_rust(create_database_client, monkeypatch):
    """The hook gets the headers from its own call, not the client's most recent
    response.

    The test makes another response arrive between parsing and the hook, changing
    the client's shared headers. The hook still sees the request charge from its own
    call. This matters when many threads or tasks share one client.
    """
    # The sync and async helpers both parse responses through the sync module.
    from azure.cosmos._helpers import _database_operations as module
    client = create_database_client
    original = module.process_backend_response

    def parse_with_interleaved_response(*args, **kwargs):
        result = original(*args, **kwargs)
        client._client_context.response_state.last_response_headers = {"x-ms-request-charge": "99"}
        client._client_context.response_state.last_response_headers = CaseInsensitiveDict(
            {"x-ms-request-charge": "99"}
        )
        return result

    monkeypatch.setattr(module, "process_backend_response", parse_with_interleaved_response)
    calls = []
    _call_create_database(client, "db1", response_hook=lambda headers, body: calls.append(headers))
    assert calls[0]["x-ms-request-charge"] == "5.25"


@pytest.mark.parametrize("hook", [False, "invalid", 0])
def test_create_rejects_non_callable_hook_before_sending_rust(create_database_client, hook):
    """A ``response_hook`` that cannot be called raises ``TypeError`` before
    anything is prepared. ``False`` and ``0`` are included because a check that only
    tested for truth would treat them as "no hook" and create the database anyway.
    """
    with pytest.raises(TypeError, match="response_hook"):
        _call_create_database(create_database_client, "db1", response_hook=hook)
    assert not create_database_client._adapter.prepared_requests


def test_create_hook_error_is_raised_unchanged_and_not_retried_rust(create_database_client):
    """An error raised by the hook reaches the caller unchanged and does not cause a
    second create.

    The hook raises ``TimeoutError``. The same error object comes back, only one
    request was made and the connection methods were not called. Retrying would be
    wrong because the database was already created.
    """
    failure = TimeoutError("customer callback failed")

    def hook(headers, body):
        raise failure

    with pytest.raises(TimeoutError) as caught:
        _call_create_database(create_database_client, "db1", timeout=5, response_hook=hook)
    assert caught.value is failure
    assert len(create_database_client._adapter.prepared_requests) == 1


def test_create_computes_deadline_once_from_raw_timeout_rust(create_database_client, monkeypatch):
    """A timeout in raw options becomes one deadline, worked out once.

    With the clock fixed at 10, a 3.5 second timeout gives a deadline of 13.5, and
    the request still carries 3.5 seconds as its own timeout. Working the deadline
    out again at each step would let a slow step restart the time allowed.
    """
    from azure.cosmos._helpers import _request_database
    client = create_database_client
    clock = [10.0]
    monkeypatch.setattr(_request_database.time, "monotonic", lambda: clock[0])
    execute = client._adapter.execute
    observed = []

    def sync_execute(prepared, *, deadline=None):
        observed.append(deadline)
        return execute(prepared, deadline=deadline)

    async def async_execute(prepared, *, deadline=None):
        observed.append(deadline)
        return await execute(prepared, deadline=deadline)

    client._adapter.execute = async_execute if isinstance(client, AsyncCosmosClient) else sync_execute
    _call_create_database(client, "db1", request_options={"timeout": 3.5})
    assert observed == [13.5]
    assert settings_options(client._adapter.prepared)["timeout_seconds"] == 3.5


@pytest.mark.parametrize("setup_seconds", [0.75, 1.25])
def test_create_client_setup_counts_against_timeout_rust(real_adapter_client, monkeypatch, setup_seconds):
    """Time the client spends getting ready on first use counts against the caller's
    timeout.

    The timeout is one second and the clock is fixed. If setup takes 0.75 seconds,
    the request is sent with the 0.25 seconds left. If setup takes 1.25 seconds,
    ``CosmosClientTimeoutError`` is raised, no request is sent and the hook is not
    called.
    """
    from azure.cosmos._backend import binding_adapter as sync_adapter_module
    from azure.cosmos.aio._backend import binding_adapter as async_adapter_module
    from azure.cosmos._helpers import _request_database
    from azure.cosmos.exceptions import CosmosClientTimeoutError
    client = real_adapter_client
    is_async = isinstance(client, AsyncCosmosClient)
    clock = [100.0]
    monkeypatch.setattr(_request_database.time, "monotonic", lambda: clock[0])
    response = (201, 0, {}, b'{"id":"db1"}', None)
    fake_create = AsyncMock(return_value=response) if is_async else MagicMock(return_value=response)
    module = async_adapter_module if is_async else sync_adapter_module
    monkeypatch.setattr(module, "_rust_module", SimpleNamespace(
        create_database=fake_create, create_database_async=fake_create,
    ))

    def setup(*, deadline=None):
        assert deadline == (None if is_async else 101.0)
        clock[0] += setup_seconds
        return "fake-handle"

    adapter = client._adapter
    adapter._ensure_driver_handle = AsyncMock(side_effect=setup) if is_async else setup
    hook = MagicMock()
    if setup_seconds > 1:
        with pytest.raises(CosmosClientTimeoutError):
            _call_create_database(client, "db1", timeout=1, response_hook=hook)
        fake_create.assert_not_called()
        hook.assert_not_called()
    else:
        _call_create_database(client, "db1", timeout=1, response_hook=hook)
        fake_create.assert_called_once()
        assert fake_create.call_args.kwargs["timeout_seconds"] == pytest.approx(0.25)
        hook.assert_called_once()


def test_create_async_timeout_cancels_pending_request_rust(monkeypatch):
    """When an async create times out, the request still running is cancelled, and
    the SDK waits for it to stop before raising.

    The request is made to hang. Once it starts, the timer runs out.
    ``CosmosClientTimeoutError`` is raised, the request is cancelled and the success
    hook is not called.
    """
    from azure.cosmos import _operation_deadline
    from azure.cosmos.exceptions import CosmosClientTimeoutError

    real_wait = asyncio.wait
    monkeypatch.setattr(_operation_deadline, "time", SimpleNamespace(monotonic=lambda: 0.0))

    async def run():
        started = asyncio.Event()
        cancelled = asyncio.Event()
        adapter = _AsyncFakeBackend()

        async def execute(prepared, *, deadline=None):
            try:
                started.set()
                await asyncio.Event().wait()
            finally:
                await asyncio.sleep(0)
                cancelled.set()

        async def expire_after_start(tasks, **_kwargs):
            await asyncio.wait_for(started.wait(), timeout=5)
            return await real_wait(tasks, timeout=0)

        monkeypatch.setattr(_operation_deadline.asyncio, "wait", expire_after_start)
        adapter.execute = execute
        hook = MagicMock()
        with pytest.raises(CosmosClientTimeoutError):
            await AsyncDatabaseHelper(CosmosClientContext(adapter)).create_database(
                {"id": "db1"}, {}, response_hook=hook, deadline=1.0,
            )
        assert cancelled.is_set()
        hook.assert_not_called()

    asyncio.run(run())


@pytest.mark.parametrize("name", ["create_database", "create_database_async"])
@pytest.mark.parametrize("remaining", [None, 0.125, 1.0])
@pytest.mark.parametrize("include_attempts", [False, True])
def test_create_low_level_function_rejects_text_handle_rust(name, remaining, include_attempts):
    """The low-level create function refuses a plain string in place of a real
    client handle, with or without a time limit. Its ``include_attempts`` option is
    off by default.
    """
    from azure.cosmos import _rust
    prepared = build_create_database_prepared({"id": "db1"}, {})
    with pytest.raises(TypeError, match="_DriverHandle"):
        function = getattr(_rust, name)
        assert inspect.signature(function).parameters["include_attempts"].default is False
        function(
            "unregistered-create-test-handle", prepared, timeout_seconds=remaining, include_attempts=include_attempts
        )


def _assert_return_properties_overloads(client_type, method):
    if hasattr(typing, "get_overloads"):
        variants = typing.get_overloads(getattr(client_type, method))
        assert [
            typing.get_type_hints(variant, localns={"ThroughputProperties": ThroughputProperties})["return_properties"]
            for variant in variants
        ] == [typing.Literal[False], typing.Literal[True], bool]
        return

    # Python 3.10 does not retain overloads at runtime. Inspect their declarations in order.
    cls = ast.parse(inspect.getsource(client_type)).body[0]
    annotations = []
    for node in cls.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == method:
            if any(isinstance(d, ast.Name) and d.id == "overload" for d in node.decorator_list):
                args = {arg.arg: arg.annotation for arg in (*node.args.args, *node.args.kwonlyargs)}
                annotations.append(ast.unparse(args["return_properties"]))
    assert annotations == ["Literal[False]", "Literal[True]", "bool"]


@pytest.mark.parametrize("client_type", [CosmosClient, AsyncCosmosClient])
def test_create_boolean_overload_preserves_literal_overloads_rust(client_type):
    """The literal False and True overloads of create_database precede its general bool overload."""
    _assert_return_properties_overloads(client_type, "create_database")


@pytest.mark.parametrize("option, value", [
    (option, value)
    for option in ["populate_query_metrics", "session_token", "etag", "match_condition"]
    for value in [None, False, True, "value"]
    if not (value is None and option in ("etag", "match_condition"))
])
@pytest.mark.parametrize("method_name", ["create_database", "create_database_if_not_exists"])
def test_create_database_rejects_inapplicable_options_rust(create_database_client, option, value, method_name):
    """``populate_query_metrics``, ``session_token``, ``etag`` and
    ``match_condition`` are not supported by either create method. Each raises a
    ``TypeError`` that names the option. ``populate_query_metrics`` and
    ``session_token`` raise even as ``None`` or ``False``; ``etag`` and
    ``match_condition`` set to ``None`` count as not set. Nothing is sent and the
    hook is not called.
    """
    client = create_database_client
    hook = MagicMock()

    with pytest.raises(TypeError, match=f"'{option}'"):
        _call_create_database(client, "db1", method_name=method_name, response_hook=hook, **{option: value})

    assert client._adapter.prepared_requests == []
    hook.assert_not_called()


@pytest.mark.parametrize("option", ["etag", "match_condition", "if_match", "if_none_match", "access_condition"])
@pytest.mark.parametrize("method_name", ["create_database", "create_database_if_not_exists"])
def test_create_database_treats_none_condition_as_not_set_rust(create_database_client, option, method_name):
    """A condition option set to ``None`` counts as not set, so the create runs
    as if the option were left out, with no condition header."""
    client = create_database_client

    _call_create_database(client, "db1", method_name=method_name, **{option: None})

    assert client._adapter.prepared_requests
    for prepared in client._adapter.prepared_requests:
        headers = wire_headers(prepared)
        assert "if-match" not in headers
        assert "if-none-match" not in headers


@pytest.mark.parametrize(
    "args, kwargs",
    [
        (("db1", False, 400), {}),
        (("db1", None, 400), {}),
        (("db1", 400), {}),
        ((), {}),
        (("db1",), {"id": "other"}),
    ],
)
@pytest.mark.parametrize("method_name", ["create_database", "create_database_if_not_exists"])
def test_create_database_rejects_invalid_arguments_rust(create_database_client, args, kwargs, method_name):
    """Arguments that do not fit the method signature raise ``TypeError`` before
    anything is sent. The cases are: extra positional arguments, throughput passed
    as the second positional argument, no id, and the id given both by position and
    by name.
    """
    client = create_database_client
    with pytest.raises(TypeError):
        _call_create_database(client, *args, method_name=method_name, **kwargs)
    assert client._adapter.prepared_requests == []


@pytest.mark.parametrize("keyword_id", [False, True])
@pytest.mark.parametrize("return_properties", [False, True])
@pytest.mark.parametrize("throughput", [None, 400, ThroughputProperties(auto_scale_max_throughput=4000)])
@pytest.mark.parametrize("workflow", ["create", "existing", "missing", "race"])
def test_create_database_preserves_supported_settings_rust(
    create_database_client, keyword_id, return_properties, throughput, workflow
):
    """Supported settings are kept in all four ways a create can go: ``create`` (one
    create), ``existing`` (one read finds it), ``missing`` (read, then create) and
    ``race`` (read, create fails because someone else created it first, read again).

    In every case the custom header, throughput bucket and timeout are sent, the id
    works by position or by name, and ``return_properties`` decides whether
    properties are returned. Throughput is sent only on the create request, never on
    a read. The hook is called once, with the final response, and the connection
    methods are never called.
    """
    client = create_database_client
    method_name = "create_database" if workflow == "create" else "create_database_if_not_exists"
    if workflow in ("missing", "race"):
        client._adapter.responses = [
            BackendResponse(
                status_code=404,
                headers=CaseInsensitiveDict({}),
                body=b'{"code":"NotFound","message":"missing"}',
            ),
            _created_response(),
        ]
        if workflow == "race":
            client._adapter.responses.insert(
                1,
                BackendResponse(
                    status_code=409,
                    headers=CaseInsensitiveDict({"x-ms-request-charge": "2.0"}),
                    body=b'{"code":"Conflict","message":"another caller created db1"}',
                ),
            )
            client._adapter.responses[-1] = BackendResponse(
                status_code=200,
                headers=CaseInsensitiveDict({"x-ms-request-charge": "5.25"}),
                body=b'{"id":"db1","_rid":"rid1"}',
            )
    elif workflow == "existing":
        client._adapter.responses = [
            BackendResponse(
                status_code=200,
                headers=CaseInsensitiveDict({"x-ms-request-charge": "5.25"}),
                body=b'{"id":"db1","_rid":"rid1"}',
            )
        ]
    hook = MagicMock()
    kwargs = {
        "offer_throughput": throughput,
        "return_properties": return_properties,
        "response_hook": hook,
        "initial_headers": {"x-custom": "value"},
        "throughput_bucket": 9,
        "timeout": 3.5,
    }
    args = () if keyword_id else ("db1",)
    if keyword_id:
        kwargs["id"] = "db1"

    result = _call_create_database(client, *args, method_name=method_name, **kwargs)

    proxy_type = AsyncDatabaseProxy if isinstance(client, AsyncCosmosClient) else DatabaseProxy
    if return_properties:
        proxy, properties = result
        assert isinstance(properties, CosmosDict)
        assert properties == {"id": "db1", "_rid": "rid1"}
    else:
        proxy = result
    assert isinstance(proxy, proxy_type)
    assert proxy.id == "db1"
    headers = wire_headers(client._adapter.prepared)
    assert all(headers.get(key.lower()) == str(value) for key, value in ({"x-custom": "value"}).items())
    assert headers["x-ms-cosmos-throughput-bucket"] == '9'
    assert settings_options(client._adapter.prepared)["timeout_seconds"] == 3.5
    if throughput is None or workflow in ("existing", "race"):
        assert "offerThroughput" not in headers
        assert "autoUpgradePolicy" not in headers
    elif isinstance(throughput, int):
        assert headers["x-ms-offer-throughput"] == str(throughput)
    else:
        assert json.loads(headers["x-ms-cosmos-offer-autopilot-settings"])["maxThroughput"] == 4000
    hook.assert_called_once_with(
        {"x-ms-request-charge": "5.25"}, {"id": "db1", "_rid": "rid1"}
    )
    expected_operations = {
        "create": [OP_CREATE_DATABASE],
        "existing": [OP_READ_DATABASE],
        "missing": [OP_READ_DATABASE, OP_CREATE_DATABASE],
        "race": [OP_READ_DATABASE, OP_CREATE_DATABASE, OP_READ_DATABASE],
    }
    assert [p.op for p in client._adapter.prepared_requests] == expected_operations[workflow]
    if workflow != "create":
        read_headers = wire_headers(client._adapter.prepared_requests[0])
        assert "offerThroughput" not in read_headers
        assert "autoUpgradePolicy" not in read_headers
    if workflow == "race":
        assert headers == read_headers
        create_headers = wire_headers(client._adapter.prepared_requests[1])
        if isinstance(throughput, int):
            assert create_headers["x-ms-offer-throughput"] == str(throughput)
        elif throughput is not None:
            assert json.loads(create_headers["x-ms-cosmos-offer-autopilot-settings"])["maxThroughput"] == 4000


@pytest.mark.parametrize("client_type", [CosmosClient, AsyncCosmosClient])
@pytest.mark.parametrize("method_name", ["create_database", "create_database_if_not_exists"])
def test_create_database_signature_is_keyword_only_after_id_rust(client_type, method_name):
    """Both create methods take the database id by position or by name, and
    everything else by name only. The id has no default, and ``offer_throughput``
    must be passed by name. This stops a throughput value passed by position from
    landing on the wrong argument.
    """
    parameters = inspect.signature(getattr(client_type, method_name)).parameters
    assert parameters["id"].kind == inspect.Parameter.POSITIONAL_OR_KEYWORD
    assert parameters["id"].default is inspect.Parameter.empty
    assert parameters["offer_throughput"].kind == inspect.Parameter.KEYWORD_ONLY
    assert not any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in parameters.values())


@pytest.mark.parametrize(
    "statuses",
    [
        [409],
        [403],
        [404, 403],
        [404, 500],
        [404, 409, 404],
        [404, 409, 403],
        [404, 409, 409],
        [404, 409, 500],
    ],
)
def test_if_not_exists_makes_at_most_three_requests_and_raises_last_error_rust(create_database_client, statuses):
    """Get-or-create reads, creates if the read found nothing, and reads once more
    if the create hit a conflict. Each case here fails at a different step.

    No more than three requests are ever sent. The error raised has the status and
    message of the last request, the client's last activity id matches that request,
    and the success hook is not called.
    """
    client = create_database_client
    client._adapter.responses = [
        BackendResponse(
            status_code=status,
            headers=CaseInsensitiveDict({"x-ms-activity-id": f"step-{index}"}),
            body=json.dumps({"message": f"failure-{index}"}).encode(),
        )
        for index, status in enumerate(statuses)
    ]
    hook = MagicMock()

    with pytest.raises(CosmosHttpResponseError) as error:
        _call_create_database(
            client, "db1", method_name="create_database_if_not_exists", response_hook=hook
        )

    assert error.value.status_code == statuses[-1]
    assert f"failure-{len(statuses) - 1}" in str(error.value)
    assert [p.op for p in client._adapter.prepared_requests] == [
        OP_READ_DATABASE, OP_CREATE_DATABASE, OP_READ_DATABASE
    ][:len(statuses)]
    assert client._client_context.response_state.last_response_headers["x-ms-activity-id"] == f"step-{len(statuses) - 1}"
    hook.assert_not_called()


@pytest.mark.parametrize("failure_type", [ServiceRequestError, asyncio.CancelledError])
def test_if_not_exists_final_read_error_or_cancellation_is_raised_unchanged_rust(
    create_database_client, failure_type
):
    """The read finds nothing, the create hits a conflict, and the final read fails
    with a transport error or is cancelled.

    The same exception object reaches the caller. A cancel stays a cancel and is not
    turned into an ordinary error. All three requests were sent in order, no more
    were sent, and the success hook is not called.
    """
    client = create_database_client
    failure = failure_type("follow-up interrupted")
    responses = [
        BackendResponse(status_code=404, headers={}, body=b'{"message":"missing"}'),
        BackendResponse(status_code=409, headers={}, body=b'{"message":"exists"}'),
        failure,
    ]
    mock_type = AsyncMock if isinstance(client, AsyncCosmosClient) else MagicMock
    execute = mock_type(side_effect=responses)
    client._adapter.execute = execute
    hook = MagicMock()

    with pytest.raises(failure_type) as error:
        _call_create_database(
            client, "db1", method_name="create_database_if_not_exists", response_hook=hook
        )

    assert error.value is failure
    assert [call.args[0].op for call in execute.call_args_list] == [
        OP_READ_DATABASE, OP_CREATE_DATABASE, OP_READ_DATABASE
    ]
    hook.assert_not_called()


@pytest.mark.parametrize("client_type", [CosmosClient, AsyncCosmosClient])
def test_public_create_database_hands_off_to_helper_rust(client_type):
    """The public ``create_database`` (sync and async) passes the work to an
    internal helper. Its source does not build a request adapter, check whether
    Rust can be used, or call the connection's ``CreateDatabase`` directly.
    """
    source = inspect.getsource(client_type.create_database)
    assert "BindingAdapter" not in source
    assert "can_use_rust" not in source
    assert "CreateDatabase(" not in source


@pytest.mark.parametrize("client_type", [CosmosClient, AsyncCosmosClient])
def test_public_create_database_if_not_exists_hands_off_to_helper_rust(client_type):
    """The public ``create_database_if_not_exists`` (sync and async) passes the work
    to an internal helper. Its source does not build a request adapter or call the
    connection's ``ReadDatabase`` or ``CreateDatabase`` directly.
    """
    source = inspect.getsource(client_type.create_database_if_not_exists)
    assert "BindingAdapter" not in source
    assert "ReadDatabase(" not in source
    assert "CreateDatabase(" not in source


# ---------------------------------------------------------------------------
# Async create_database_if_not_exists coverage
# ---------------------------------------------------------------------------


def test_async_if_not_exists_returns_existing_database_with_one_read_rust():
    """Async version: the database already exists, so one read is the only request.
    The hook gets the read's response, and the connection methods are not called.
    """
    async def run():
        connection = SimpleNamespace(
            last_response_headers={"x-ms-request-charge": "1.0"},
        )
        adapter = _AsyncFakeBackend(
            BackendResponse(
                status_code=200,
                headers=CaseInsensitiveDict({"x-ms-request-charge": "1.0"}),
                body=b'{"id":"db1","_rid":"existing"}',
            )
        )
        hook_calls = []

        result = await AsyncDatabaseHelper(CosmosClientContext(adapter, response_state=connection)).create_database_if_not_exists(
            {"id": "db1"},
            {"offerThroughput": 400},
            response_hook=lambda headers, body: hook_calls.append((headers, body)),
        )

        assert result["_rid"] == "existing"
        assert [request.op for request in adapter.prepared_requests] == [OP_READ_DATABASE]
        assert hook_calls == [
            (
                {"x-ms-request-charge": "1.0"},
                {"id": "db1", "_rid": "existing"},
            )
        ]

    asyncio.run(run())


def test_async_if_not_exists_creates_after_not_found_rust():
    """Async version: the read finds nothing, so the database is created. Throughput
    is sent only on the create request, the throughput bucket is sent on the read as
    well, and the hook gets the create's response.
    """
    async def run():
        connection = SimpleNamespace(
            last_response_headers={},
        )
        adapter = _AsyncFakeBackend(
            responses=[
                BackendResponse(
                    status_code=404,
                    headers=CaseInsensitiveDict({"x-ms-request-charge": "1.0"}),
                    body=b'{"message":"missing"}',
                ),
                _created_response(),
            ]
        )
        hook_calls = []

        result = await AsyncDatabaseHelper(CosmosClientContext(adapter, response_state=connection)).create_database_if_not_exists(
            {"id": "db1"},
            {"offerThroughput": 400, "throughputBucket": 7},
            response_hook=lambda headers, body: hook_calls.append((headers, body)),
        )

        assert result["_rid"] == "rid1"
        assert [request.op for request in adapter.prepared_requests] == [
            OP_READ_DATABASE,
            OP_CREATE_DATABASE,
        ]
        assert adapter.prepared_requests[0].settings.resource.offer_throughput is None
        assert "x-ms-offer-throughput" not in wire_headers(adapter.prepared_requests[0])
        assert adapter.prepared_requests[0].settings.throughput_bucket == 7
        assert adapter.prepared_requests[1].settings.resource.offer_throughput == 400
        assert wire_headers(adapter.prepared_requests[1])["x-ms-offer-throughput"] == "400"
        assert hook_calls == [
            (
                {"x-ms-request-charge": "5.25"},
                {"id": "db1", "_rid": "rid1"},
            )
        ]

    asyncio.run(run())


def test_async_if_not_exists_reads_again_after_create_conflict_rust():
    """Async version: the read finds nothing, and the create fails with a conflict
    because someone else created the database first. One more read returns that
    database.
    """
    async def run():
        connection = SimpleNamespace(
            last_response_headers={},
        )
        adapter = _AsyncFakeBackend(
            responses=[
                BackendResponse(
                    status_code=404,
                    headers=CaseInsensitiveDict({}),
                    body=b'{"message":"missing"}',
                ),
                BackendResponse(
                    status_code=409,
                    headers=CaseInsensitiveDict({"x-ms-substatus": "0"}),
                    body=b'{"message":"database exists"}',
                ),
                BackendResponse(
                    status_code=200,
                    headers=CaseInsensitiveDict({"x-ms-request-charge": "1.0"}),
                    body=b'{"id":"db1","_rid":"winner"}',
                ),
            ]
        )

        result = await AsyncDatabaseHelper(CosmosClientContext(adapter, response_state=connection)).create_database_if_not_exists(
            {"id": "db1"},
            {"offerThroughput": 400},
        )

        assert result["_rid"] == "winner"
        assert [request.op for request in adapter.prepared_requests] == [
            OP_READ_DATABASE,
            OP_CREATE_DATABASE,
            OP_READ_DATABASE,
        ]

    asyncio.run(run())


# ---------------------------------------------------------------------------
# Additional get-or-create rules
# ---------------------------------------------------------------------------


def _get_or_create_responses(statuses):
    """Build canned replies for a get-or-create run, one per status given.

    Successful steps carry a database body with a nested field, so a test can
    prove a hook's edit did not reach a value one level down. Failing steps
    carry a message instead. Every step is tagged with its own activity id and a
    request charge that counts up, which is what lets a test say which step a
    given header came from.
    """
    return [
        BackendResponse(
            status_code=status,
            headers={"x-ms-activity-id": f"step-{index}", "x-ms-request-charge": str(index + 1)},
            body=json.dumps(
                {"id": "db1", "nested": {"value": "original"}} if status < 400
                else {"message": f"failure-{index}"}
            ).encode(),
        )
        for index, status in enumerate(statuses)
    ]


@pytest.mark.parametrize("exists", [False, True])
@pytest.mark.parametrize("database_id,error_type", [
    ("db1/", ValueError),
    ("db1/child", ValueError),
    ("db1\\child", ValueError),
    ("db1#fragment", ValueError),
    ("db1?query", ValueError),
    ("db1\tvalue", ValueError),
    ("db1\rvalue", ValueError),
    ("db1\nvalue", ValueError),
    ("db1 ", ValueError),
    ("db1\n", ValueError),
    (123, TypeError),
])
def test_if_not_exists_rejects_invalid_id_before_read_rust(
    create_database_client, exists, database_id, error_type,
):
    """The database id is checked before anything is read. Ids with a slash, a
    backslash, ``#``, ``?``, a tab, a line break or a trailing space raise
    ``ValueError``, and a non-string id raises ``TypeError``. Nothing is sent and
    the hook is not called.
    """
    client = create_database_client
    fake_adapter = client._adapter
    fake_adapter.responses = _get_or_create_responses([200] if exists else [404, 201])
    hook = MagicMock()

    with pytest.raises(error_type, match="Id"):
        _call_create_database(
            client, database_id, method_name="create_database_if_not_exists", response_hook=hook,
        )

    assert fake_adapter.prepared_requests == []
    hook.assert_not_called()


@pytest.mark.parametrize("options,error", [
    ({"timeout": 0.5}, ValueError),
    ({"request_options": {"timeout": True}}, TypeError),
    ({"request_options": {"timeout": float("nan")}}, ValueError),
    ({"offer_throughput": True}, TypeError),
    ({"offer_throughput": ThroughputProperties()}, ValueError),
    ({"offer_throughput": ThroughputProperties(auto_scale_increment_percent=0)}, ValueError),
    ({"offer_throughput": ThroughputProperties(offer_throughput=400, auto_scale_max_throughput=4000)}, ValueError),
    ({"offer_throughput": 400, "initial_headers": {
        "x-ms-cosmos-offer-autopilot-settings": '{"maxThroughput":4000}',
    }}, ValueError),
    ({"request_options": {"offerThroughput": 400, "autoUpgradePolicy": '{"maxThroughput":4000}'}}, ValueError),
    ({"response_hook": False}, TypeError),
    ({"response_hook": 42}, TypeError),
    ({"initial_headers": {"If-Match": "*"}}, TypeError),
    ({"initial_headers": {"IF-NONE-MATCH": '"version"'}}, TypeError),
    ({"request_options": {"accessCondition": {"type": "IfMatch", "condition": "*"}}}, TypeError),
    ({"if_none_match": '"version"'}, TypeError),
    ({"if_match": False}, TypeError),
    ({"no_response": True}, TypeError),
    ({"request_options": {"maxItemCount": 1}}, TypeError),
    ({"initial_headers": {"x-ms-session-token": "unused"}}, TypeError),
    ({"initial_headers": {"Prefer": "return=minimal"}}, TypeError),
])
def test_if_not_exists_checks_all_options_before_sending_rust(create_database_client, options, error):
    """Get-or-create checks every option before it sends anything.

    The bad inputs cover timeouts, throughput that is not one clear choice, hooks
    that cannot be called, conditional headers and arguments, and options that do
    not apply to creating a database. A good reply is ready, yet nothing is sent.
    Checking later would let the read succeed and only then reject the create.
    """
    client = create_database_client
    client._adapter.responses = _get_or_create_responses([200])
    with pytest.raises(error):
        _call_create_database(client, "db1", method_name="create_database_if_not_exists", **options)
    assert client._adapter.prepared_requests == []


@pytest.mark.parametrize("statuses", [[200], [404, 201], [404, 409, 200]])
@pytest.mark.parametrize("mapping_name", ["request_options", "feed_options"])
@pytest.mark.parametrize("header,value", [
    ("X-MS-OFFER-THROUGHPUT", "400"),
    ("X-MS-COSMOS-OFFER-AUTOPILOT-SETTINGS", '{"maxThroughput":4000}'),
])
def test_if_not_exists_ignores_later_option_changes_and_limits_throughput_to_create_rust(
    create_database_client, statuses, mapping_name, header, value
):
    """Options are copied when the call starts, and throughput is sent only on the
    create request.

    The test changes the caller's dictionary before each request, yet every request
    still has the original values. Reads never carry throughput.

    All three outcomes are covered (found, created, created first by someone else),
    with options passed as ``request_options`` or ``feed_options``. The returned
    properties have the last request's charge, and no keys are added to the caller's
    dictionary.
    """
    client = create_database_client
    client._adapter.responses = _get_or_create_responses(statuses)
    options = {"initialHeaders": {"x-trace-id": "original", header: value}}
    execute = client._adapter.execute

    def mutate_caller():
        options["initialHeaders"]["x-trace-id"] = "changed-during-read"
        options["initialHeaders"][header] = "changed-during-read"

    def sync_execute(prepared, *, deadline=None):
        mutate_caller()
        return execute(prepared, deadline=deadline)

    async def async_execute(prepared, *, deadline=None):
        mutate_caller()
        return await execute(prepared, deadline=deadline)

    client._adapter.execute = async_execute if isinstance(client, AsyncCosmosClient) else sync_execute
    proxy, properties = _call_create_database(
        client, "db1", method_name="create_database_if_not_exists",
        return_properties=True, **{mapping_name: options},
    )
    assert proxy.id == "db1"
    assert len(client._adapter.prepared_requests) == len(statuses)
    assert properties.get_response_headers()["x-ms-request-charge"] == str(len(statuses))
    for prepared in client._adapter.prepared_requests:
        headers = wire_headers(prepared)
        assert headers["x-trace-id"] == "original"
        if prepared.op == OP_CREATE_DATABASE:
            assert headers[header.lower()] == value
        else:
            assert "x-ms-offer-throughput" not in headers
            assert "x-ms-cosmos-offer-autopilot-settings" not in headers
    assert set(options) == {"initialHeaders"}


@pytest.mark.parametrize("method_name", ["create_database", "create_database_if_not_exists"])
@pytest.mark.parametrize("kind", [
    "function", "method", "partial", "callable", "partial-callable", "async-generator",
])
def test_creation_rejects_async_hook_before_sending_rust(create_database_client, method_name, kind):
    """An async response hook raises ``TypeError`` before anything is sent. This
    covers an async function, a method, a ``partial``, a callable object and an
    async generator, for both create methods.
    """
    async def hook(_headers, _body):
        pytest.fail("An asynchronous response hook must not run")

    class AsyncHook:
        def __bool__(self):
            return False

        async def __call__(self, _headers, _body):
            pytest.fail("An asynchronous response hook must not run")

    async def generator_hook(_headers, body):
        pytest.fail("An asynchronous generator hook must not run")
        yield body

    callable_hook = AsyncHook()
    hooks = {
        "function": hook,
        "method": callable_hook.__call__,
        "partial": partial(hook),
        "callable": callable_hook,
        "partial-callable": partial(callable_hook),
        "async-generator": generator_hook,
    }
    client = create_database_client
    fake_adapter = client._adapter
    with pytest.raises(TypeError, match=f"{method_name} response_hook must be synchronous"):
        _call_create_database(
            client, "db1", method_name=method_name, response_hook=hooks[kind],
        )
    assert fake_adapter.prepared_requests == []


def test_if_not_exists_accepts_partial_of_sync_hook_rust(create_database_client):
    """A ``functools.partial`` that wraps a normal function is accepted as a hook.
    It is called once with the read's response.
    """
    client = create_database_client
    calls = []

    def hook(headers, body):
        calls.append((headers["x-ms-activity-id"], body["id"]))

    client._adapter.responses = _get_or_create_responses([200])
    proxy = _call_create_database(
        client, "db1", method_name="create_database_if_not_exists", response_hook=partial(hook),
    )
    assert proxy.id == "db1"
    assert calls == [("step-0", "db1")]


@pytest.mark.parametrize("statuses", [[200], [404, 201], [404, 409, 200]])
def test_if_not_exists_hook_gets_final_response_as_own_copy_rust(create_database_client, monkeypatch, statuses):
    """The hook is called once, with the response of the last request, and gets its
    own copy.

    Another response is made to arrive just before the hook, changing the client's
    shared headers, and the hook still gets the last response of its own call. The
    hook edits the headers, the id and a nested field. None of these edits reach the
    caller, and the returned proxy still uses the requested id.
    """
    # The sync and async helpers both parse responses through the sync module.
    from azure.cosmos._helpers import _database_operations as module
    client = create_database_client
    client._adapter.responses = _get_or_create_responses(statuses)
    parse = module.process_backend_response
    calls = []

    def interleaved_response(*args, **kwargs):
        result = parse(*args, **kwargs)
        client._client_context.response_state.last_response_headers = {"x-ms-activity-id": "another-call"}
        return result

    class Hook:
        def __bool__(self):
            return False

        def __call__(self, headers, body):
            calls.append(dict(headers))
            headers["x-ms-activity-id"] = "edited"
            body.get_response_headers()["x-ms-activity-id"] = "edited"
            body["id"] = "different-database"
            body["nested"]["value"] = "edited"

    monkeypatch.setattr(module, "process_backend_response", interleaved_response)
    proxy, properties = _call_create_database(
        client, "db1", method_name="create_database_if_not_exists",
        return_properties=True, response_hook=Hook(),
    )
    assert len(calls) == 1
    assert calls[0]["x-ms-activity-id"] == f"step-{len(statuses) - 1}"
    assert proxy.id == "db1"
    assert properties["nested"]["value"] == "original"
    assert properties.get_response_headers()["x-ms-activity-id"] == f"step-{len(statuses) - 1}"


@pytest.mark.parametrize("statuses", [[200], [404, 201], [404, 409, 200]])
@pytest.mark.parametrize("failure", [
    TimeoutError("customer hook"),
    CosmosResourceNotFoundError(status_code=404, message="customer hook"),
    CosmosResourceExistsError(status_code=409, message="customer hook"),
])
def test_if_not_exists_hook_error_does_not_trigger_more_requests_rust(create_database_client, statuses, failure):
    """An error raised by the hook goes to the caller and is never treated as a
    service response.

    The hook raises timeout, not-found and conflict errors; the last two are the
    kinds the SDK uses to decide whether to create or read again. The same error
    object is raised, and no extra request is sent.
    """
    client = create_database_client
    client._adapter.responses = _get_or_create_responses(statuses)

    def hook(headers, body):
        raise failure

    with pytest.raises(type(failure)) as caught:
        _call_create_database(
            client, "db1", method_name="create_database_if_not_exists",
            timeout=5, response_hook=hook,
        )
    assert caught.value is failure
    assert len(client._adapter.prepared_requests) == len(statuses)


@pytest.mark.parametrize("expire_after", [1, 2, 3])
def test_if_not_exists_stops_when_deadline_passes_rust(
    create_database_client, monkeypatch, expire_after
):
    """Once the deadline passes, no more requests are sent and the success hook is
    not called.

    The clock jumps past the deadline during the first, second or third request.
    That request still gets its response, but the next check raises
    ``CosmosClientTimeoutError``, even after the final successful read. Every
    request gets the same deadline.
    """
    from azure.cosmos._helpers import _request_database
    from azure.cosmos.exceptions import CosmosClientTimeoutError
    client = create_database_client
    client._adapter.responses = _get_or_create_responses([404, 409, 200])
    clock = [100.0]
    monkeypatch.setattr(_request_database.time, "monotonic", lambda: clock[0])
    execute = client._adapter.execute
    deadlines = []

    def before_request(deadline):
        deadlines.append(deadline)
        if len(deadlines) == expire_after:
            clock[0] = 105.0

    def sync_execute(prepared, *, deadline=None):
        before_request(deadline)
        return execute(prepared, deadline=deadline)

    async def async_execute(prepared, *, deadline=None):
        before_request(deadline)
        return await execute(prepared, deadline=deadline)

    client._adapter.execute = async_execute if isinstance(client, AsyncCosmosClient) else sync_execute
    hook = MagicMock()
    with pytest.raises(CosmosClientTimeoutError):
        _call_create_database(
            client, "db1", method_name="create_database_if_not_exists",
            request_options={"timeout": 5}, response_hook=hook,
        )
    assert deadlines == [105.0] * expire_after
    hook.assert_not_called()


def test_if_not_exists_each_request_gets_only_time_left_rust(real_adapter_client, monkeypatch):
    """Each request is given only the time left, not the full timeout. The timeout
    is five seconds, client setup takes one second and each request takes one
    second, so the three requests get four, three and two seconds.
    """
    from azure.cosmos._backend import binding_adapter as sync_adapter_module
    from azure.cosmos.aio._backend import binding_adapter as async_adapter_module
    from azure.cosmos._helpers import _request_database
    client = real_adapter_client
    is_async = isinstance(client, AsyncCosmosClient)
    module = async_adapter_module if is_async else sync_adapter_module
    clock = [100.0]
    monkeypatch.setattr(_request_database.time, "monotonic", lambda: clock[0])
    responses = iter(_get_or_create_responses([404, 409, 200]))
    remaining = []

    def fake_send(handle, prepared, *, timeout_seconds=None):
        remaining.append(timeout_seconds)
        clock[0] += 1
        response = next(responses)
        return response.status_code, 0, response.headers, response.body, None

    fake_call = AsyncMock(side_effect=fake_send) if is_async else MagicMock(side_effect=fake_send)
    monkeypatch.setattr(module, "_rust_module", SimpleNamespace(
        create_database=fake_call, create_database_async=fake_call,
        read_database=fake_call, read_database_async=fake_call,
    ))

    def setup(*, deadline=None):
        assert deadline == (None if is_async else 105.0)
        if not remaining:
            clock[0] += 1
        return "fake-handle"

    adapter = client._adapter
    adapter._ensure_driver_handle = AsyncMock(side_effect=setup) if is_async else setup

    _call_create_database(client, "db1", method_name="create_database_if_not_exists", timeout=5)
    assert remaining == [4.0, 3.0, 2.0]
    assert [call.args[1].op for call in fake_call.call_args_list] == [
        OP_READ_DATABASE,
        OP_CREATE_DATABASE,
        OP_READ_DATABASE,
    ]


@pytest.mark.parametrize("stage", [1, 2, 3])
@pytest.mark.parametrize("cancel", [False, True])
def test_if_not_exists_async_timeout_or_cancel_stops_running_request_rust(stage, cancel):
    """When the async get-or-create stops, the request in progress is cancelled, and
    the SDK waits for it to finish before raising.

    Each of the three requests is made to hang in turn and is stopped either by the
    deadline or by cancelling the task. In all six cases the hanging request is
    cleaned up, no later request is sent and the success hook is not called. A
    cancel is raised as ``asyncio.CancelledError`` and a timeout as
    ``CosmosClientTimeoutError``.
    """
    import time
    from azure.cosmos.exceptions import CosmosClientTimeoutError

    async def run():
        entered, drained = asyncio.Event(), asyncio.Event()
        adapter = _AsyncFakeBackend(responses=_get_or_create_responses([404, 409, 200]))
        execute = adapter.execute
        calls = []

        async def blocking_execute(prepared, *, deadline=None):
            calls.append(prepared.op)
            if len(calls) == stage:
                entered.set()
                try:
                    await asyncio.Event().wait()
                finally:
                    drained.set()
            return await execute(prepared, deadline=deadline)

        adapter.execute = blocking_execute
        hook = MagicMock()
        task = asyncio.create_task(AsyncDatabaseHelper(CosmosClientContext(adapter)).create_database_if_not_exists(
            {"id": "db1"}, {}, response_hook=hook,
            deadline=None if cancel else time.monotonic() + 0.5,
        ))
        # On a busy machine the deadline could run out before the hanging request
        # starts; fail at once in that case instead of waiting forever.
        waiter = asyncio.ensure_future(entered.wait())
        await asyncio.wait({waiter, task}, return_when=asyncio.FIRST_COMPLETED)
        waiter.cancel()
        assert entered.is_set(), "the call ended before the hanging request started"
        if cancel:
            task.cancel()
        with pytest.raises(asyncio.CancelledError if cancel else CosmosClientTimeoutError):
            await task
        assert drained.is_set()
        assert len(calls) == stage
        hook.assert_not_called()

    asyncio.run(run())


@pytest.mark.parametrize("client_type", [CosmosClient, AsyncCosmosClient])
def test_if_not_exists_boolean_overload_preserves_literal_overloads_rust(client_type):
    """Get-or-create declares the same three overloads, in the same order, as create_database."""
    _assert_return_properties_overloads(client_type, "create_database_if_not_exists")


@pytest.mark.parametrize("method_name", ["create_database", "create_database_if_not_exists"])
@pytest.mark.parametrize("options,error", [
    ({"offer_throughput": ThroughputProperties(offer_throughput="4000")}, TypeError),
    ({"offer_throughput": ThroughputProperties(offer_throughput=True)}, TypeError),
    ({"offer_throughput": ThroughputProperties(offer_throughput=4000.0)}, TypeError),
    ({"offer_throughput": ThroughputProperties(auto_scale_max_throughput="4000")}, TypeError),
    ({"offer_throughput": ThroughputProperties(auto_scale_max_throughput=True)}, TypeError),
    ({"offer_throughput": ThroughputProperties(
        auto_scale_max_throughput=4000, auto_scale_increment_percent=False,
    )}, TypeError),
    ({"offer_throughput": ThroughputProperties(
        auto_scale_max_throughput=4000, auto_scale_increment_percent=1.5,
    )}, TypeError),
    ({"offer_throughput": 2**63}, ValueError),
    ({"offer_throughput": -(2**63) - 1}, ValueError),
    ({"request_options": {"offerThroughput": "4000"}}, TypeError),
    ({"request_options": {"offerThroughput": False}}, TypeError),
    ({"feed_options": {"offerThroughput": 2**80}}, ValueError),
    ({"request_options": {"autoUpgradePolicy": {"maxThroughput": 4000}}}, TypeError),
    ({"feed_options": {"autoUpgradePolicy": 4000}}, TypeError),
])
def test_creation_values_fail_before_any_request_rust(create_database_client, method_name, options, error):
    """Throughput values of the wrong type, or outside the signed 64-bit integer
    range, raise an error before any request is sent. This holds for both create
    methods.
    """
    client = create_database_client
    fake_adapter = client._adapter
    fake_adapter.responses = _get_or_create_responses([200])
    hook = MagicMock()
    with pytest.raises(error):
        _call_create_database(client, "db1", method_name=method_name, response_hook=hook, **options)
    assert fake_adapter.prepared_requests == []
    hook.assert_not_called()


@pytest.mark.parametrize("method_name", ["create_database", "create_database_if_not_exists"])
@pytest.mark.parametrize("mapping_name", ["request_options", "feed_options"])
@pytest.mark.parametrize("throughput", [None, 0, -(2**63), 2**63 - 1])
def test_manual_throughput_accepts_any_64_bit_value_rust(
    create_database_client, method_name, mapping_name, throughput
):
    """Fixed throughput from raw options is accepted for any value that fits in a
    signed 64-bit integer, including both ends of the range. ``None`` and ``0``
    leave throughput unset.
    """
    client = create_database_client
    statuses = [201] if method_name == "create_database" else [404, 201]
    client._adapter.responses = _get_or_create_responses(statuses)
    _call_create_database(
        client, "db1", method_name=method_name, **{mapping_name: {"offerThroughput": throughput}},
    )
    assert client._adapter.prepared.settings.resource.offer_throughput == (throughput or None)


@pytest.mark.parametrize("method_name,statuses", [
    ("create_database", [201]),
    ("create_database_if_not_exists", [200]),
    ("create_database_if_not_exists", [404, 201]),
    ("create_database_if_not_exists", [404, 409, 200]),
])
@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("typed,raw,explicit,expected", [
    ({}, {}, {}, ("Low", "7")),
    ({}, {}, {"priority": None, "throughput_bucket": 0}, ("Low", "7")),
    ({}, {}, {"priority": "", "throughput_bucket": None}, ("Low", "7")),
    ({}, {"x-ms-cosmos-priority-level": "High", "X-MS-COSMOS-THROUGHPUT-BUCKET": "2"},
     {}, ("High", "2")),
    ({"priorityLevel": "High", "throughputBucket": 3}, {}, {}, ("High", "3")),
    ({"priorityLevel": "Low", "throughputBucket": 2},
     {"x-ms-cosmos-priority-level": "Low", "x-ms-cosmos-throughput-bucket": "2"},
     {"priority": "High", "throughput_bucket": 3}, ("High", "3")),
    ({"priorityLevel": "High", "throughputBucket": 3},
     {"x-ms-cosmos-priority-level": "Low", "x-ms-cosmos-throughput-bucket": "2"},
     {"priority": None, "throughput_bucket": 0}, ("Low", "2")),
])
def test_database_defaults_and_overrides_are_stable_across_every_step_rust(
    create_database_client, method_name, statuses, reverse, typed, raw, explicit, expected,
):
    """Priority and throughput bucket can come from client defaults, typed options,
    raw headers or explicit arguments. Each case checks the expected result on every
    request of the call, whatever the order of the options. Explicit ``None``,
    ``""`` or ``0`` count as not set.

    Throughput is sent only on the create request, and no ``Prefer`` header is sent.
    """
    from copy import deepcopy
    from azure.cosmos._helpers._client_context import CosmosClientContext, ClientOperationDefaults
    client = create_database_client
    fake_adapter = client._adapter
    fake_adapter.responses = _get_or_create_responses(statuses)
    client._client_context = CosmosClientContext(
        client._adapter, ClientOperationDefaults(priority="Low", throughput_bucket=7, no_response_on_write=True),
    )
    entries = [*typed.items(), ("initialHeaders", raw), ("offerThroughput", 1000)]
    options = dict(reversed(entries) if reverse else entries)
    original = deepcopy(options)
    result = _call_create_database(
        client, "db1", method_name=method_name, request_options=options, offer_throughput=4000, **explicit,
    )
    assert result.id == "db1"
    assert options == original
    recorded_headers = [wire_headers(request) for request in fake_adapter.prepared_requests]
    assert len(recorded_headers) == len(statuses)
    for index, headers in enumerate(recorded_headers):
        assert (headers["x-ms-cosmos-priority-level"], headers["x-ms-cosmos-throughput-bucket"]) == expected
        creates = method_name == "create_database" or index == 1
        assert headers.get("x-ms-offer-throughput") == ("4000" if creates else None)
        assert "prefer" not in headers


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("option,header,value,override", [
    ("offerThroughput", "x-ms-offer-throughput", 1000, 4000),
    ("autoUpgradePolicy", "x-ms-cosmos-offer-autopilot-settings",
     '{"maxThroughput":1000}', '{"maxThroughput":4000}'),
    ("contentType", "content-type", "application/json", "application/custom+json"),
    ("correlatedActivityId", "x-ms-cosmos-correlated-activityid", "raw", "typed"),
])
def test_get_or_create_typed_options_override_headers_without_order_dependency_rust(
    create_database_client, reverse, option, header, value, override,
):
    """For throughput, autoscale, content type and correlated activity id, a typed
    option wins over the same value given as a raw header, whatever their order.
    Throughput and autoscale are still left off the reads.
    """
    client = create_database_client
    client._adapter.responses = _get_or_create_responses([404, 409, 200])
    entries = [(option, override), ("initialHeaders", {header.upper(): str(value)})]
    options = dict(reversed(entries) if reverse else entries)
    _call_create_database(client, "db1", method_name="create_database_if_not_exists", request_options=options)
    for request in client._adapter.prepared_requests:
        if option in ("offerThroughput", "autoUpgradePolicy") and request.op == OP_READ_DATABASE:
            assert header not in wire_headers(request)
        else:
            assert wire_headers(request)[header] == str(override)


@pytest.mark.parametrize("method_name", ["create_database", "create_database_if_not_exists"])
@pytest.mark.parametrize("offer", [4000, ThroughputProperties(auto_scale_max_throughput=4000)])
def test_explicit_throughput_replaces_invalid_unused_nested_values_rust(create_database_client, method_name, offer):
    """When ``offer_throughput`` is given, invalid throughput values in raw options
    are replaced rather than rejected. The caller's options are not changed.
    """
    client = create_database_client
    client._adapter.responses = _get_or_create_responses(
        [201] if method_name == "create_database" else [404, 201]
    )
    options = {"offerThroughput": "invalid", "autoUpgradePolicy": {"maxThroughput": "invalid"}}
    _call_create_database(client, "db1", method_name=method_name, offer_throughput=offer, request_options=options)
    resource = client._adapter.prepared.settings.resource
    if offer == 4000:
        assert resource.offer_throughput == 4000
        assert resource.autoscale_settings is None
    else:
        assert json.loads(resource.autoscale_settings) == {"maxThroughput": 4000}
        assert resource.offer_throughput is None
    assert options == {"offerThroughput": "invalid", "autoUpgradePolicy": {"maxThroughput": "invalid"}}


@pytest.mark.parametrize("method_name", ["create_database", "create_database_if_not_exists"])
@pytest.mark.parametrize("options", [{}, {"priority": None, "throughput_bucket": None},
                                    {"priority": "", "throughput_bucket": 0}])
def test_unset_priority_and_bucket_send_no_headers_rust(create_database_client, method_name, options):
    """With no client defaults, and priority and throughput bucket missing,
    ``None``, ``""`` or ``0``, no priority, throughput bucket or throughput is sent
    on any request.
    """
    client = create_database_client
    client._adapter.responses = _get_or_create_responses(
        [201] if method_name == "create_database" else [404, 409, 200]
    )
    _call_create_database(client, "db1", method_name=method_name, **options)
    for request in client._adapter.prepared_requests:
        assert request.settings.priority is None
        assert request.settings.throughput_bucket is None
        assert request.settings.resource.offer_throughput is None
        assert request.settings.resource.autoscale_settings is None
        assert not {
            "x-ms-cosmos-priority-level", "x-ms-cosmos-throughput-bucket",
            "x-ms-offer-throughput", "x-ms-cosmos-offer-autopilot-settings",
        }.intersection(wire_headers(request))


# ---------------------------------------------------------------------------
# delete_database
# ---------------------------------------------------------------------------


def _deleted_response() -> BackendResponse:
    """Return a successful delete reply: status 204 (no content), a request charge, and
    no body.
    """
    return BackendResponse(
        status_code=204,
        headers=CaseInsensitiveDict({"x-ms-request-charge": "4.24"}),
        body=b"",
    )


@pytest.fixture(params=[False, True], ids=["sync", "aio"])
def delete_database_client(request):
    """Build a client for the delete tests, once sync and once async.

    The client starts with an earlier activity id already
    recorded, so a test can check that the hook gets this call's headers. The reply
    is a successful delete: headers but no body.
    """
    is_async = request.param
    client_type = AsyncCosmosClient if is_async else CosmosClient
    client = object.__new__(client_type)
    client._response_state = SimpleNamespace(
        last_response_headers=CaseInsensitiveDict({"x-ms-activity-id": "stale"}),
    )
    response = BackendResponse(
        status_code=204,
        headers=CaseInsensitiveDict({
            "x-ms-request-charge": "4.24",
            "x-ms-activity-id": "delete-one",
        }),
        body=b"",
        diagnostics="activity=delete-one requests=1",
    )
    client._adapter = _AsyncFakeBackend(response) if is_async else _FakeBackend(response)
    execute_mock = AsyncMock if is_async else MagicMock
    client._adapter.execute = execute_mock(wraps=client._adapter.execute)
    client._client_context = CosmosClientContext(client._adapter)
    return client


def _call_delete_database(client, *args, **kwargs):
    """Call ``delete_database`` and wait for it if the client is async."""
    result = client.delete_database(*args, **kwargs)
    return run_async(result) if inspect.isawaitable(result) else result


@pytest.mark.parametrize("options,expected", [
    ({}, ("Low", "7")),
    ({"priority": None, "throughput_bucket": 0}, ("Low", "7")),
    ({"priority": "High", "throughput_bucket": 3}, ("High", "3")),
    ({"initial_headers": {
        "X-MS-COSMOS-PRIORITY-LEVEL": "High", "x-ms-cosmos-throughput-bucket": "2",
    }}, ("High", "2")),
    ({"request_options": {"priorityLevel": "High", "throughputBucket": 4}}, ("High", "4")),
])
def test_delete_database_preserves_client_defaults_and_overrides_rust(
    delete_database_client, options, expected,
):
    """Client-level priority and throughput bucket are sent unless the call sets its
    own value, as a keyword, a header, or in ``request_options``. Passing ``None``
    or ``0`` keeps the client default.
    """
    client = delete_database_client
    client._client_context = CosmosClientContext(
        client._adapter, ClientOperationDefaults(priority="Low", throughput_bucket=7),
    )
    assert _call_delete_database(client, "db1", **options) is None
    headers = wire_headers(client._adapter.prepared)
    assert (headers["x-ms-cosmos-priority-level"], headers["x-ms-cosmos-throughput-bucket"]) == expected


@pytest.mark.parametrize("option,key", [
    ("session_token", "sessionToken"),
    ("populate_query_metrics", "populateQueryMetrics"),
])
@pytest.mark.parametrize("source,other_source", [
    ("keyword", None),
    ("request_options", None),
    ("feed_options", None),
    ("request_options", "feed_options"),
    ("feed_options", "request_options"),
])
@pytest.mark.parametrize("value", [None, False, True, "unused"])
def test_delete_database_rejects_obsolete_options_before_sending_rust(
    delete_database_client, option, key, source, other_source, value
):
    """Removed options are refused before anything is deleted.

    ``session_token`` and ``populate_query_metrics`` raise ``TypeError``, whether
    given as a keyword or inside ``request_options`` or ``feed_options``, and even
    when the value is ``None`` or ``False``. Giving both dictionaries does not get
    around the check.

    A delete cannot be undone, so the caller must be told the option is not
    supported before the database is removed. No request is sent, the hook does not
    run, and the caller's arguments are not changed.
    """
    client = delete_database_client
    adapter = client._adapter
    hook = MagicMock()
    kwargs = {option: value} if source == "keyword" else {source: {key: value}}
    if other_source is not None:
        kwargs[other_source] = {}
    original = deepcopy(kwargs)
    with pytest.raises(TypeError, match=f"'{option}'"):
        _call_delete_database(client, "db1", response_hook=hook, **kwargs)
    assert kwargs == original
    adapter.execute.assert_not_called()
    hook.assert_not_called()


@pytest.mark.parametrize("value", [None, False, True])
def test_delete_database_rejects_positional_query_metrics_rust(delete_database_client, value):
    """A second positional argument raises ``TypeError``.

    Older versions of the SDK accepted ``populate_query_metrics`` in this position.
    It is no longer supported, so the call is refused and nothing is deleted.
    """
    client = delete_database_client
    with pytest.raises(TypeError):
        _call_delete_database(client, "db1", value)
    client._adapter.execute.assert_not_called()


def test_delete_database_hook_gets_its_own_copy_of_headers_rust(delete_database_client):
    """The delete hook gets one argument: its own copy of the headers.

    A successful delete has no body, so the hook gets only the headers and the call
    returns ``None``. Header names can be looked up in any letter case, and by the
    time the hook runs the client has already recorded this call's headers.

    The copy is separate from the client's record: changing the client's headers
    later does not change the copy, and clearing the copy does not clear the
    client's record. The headers also include the diagnostics header.
    """
    client = delete_database_client
    adapter = client._adapter
    calls = []

    def hook(headers):
        assert client._client_context.response_state.last_response_headers["x-ms-activity-id"] == "delete-one"
        assert headers["X-MS-ACTIVITY-ID"] == "delete-one"
        assert headers["X-MS-REQUEST-CHARGE"] == "4.24"
        calls.append(headers)

    assert _call_delete_database(client, "db1", response_hook=hook) is None
    assert len(calls) == 1
    assert calls[0] is not client._client_context.response_state.last_response_headers
    adapter.execute.assert_called_once()
    assert calls[0]["x-ms-cosmos-sdk-diagnostics"] == "activity=delete-one requests=1"
    client._client_context.response_state.last_response_headers["x-ms-activity-id"] = "later-operation"
    assert calls[0]["x-ms-activity-id"] == "delete-one"
    calls[0].clear()
    assert client._client_context.response_state.last_response_headers["x-ms-request-charge"] == "4.24"


def test_delete_database_hook_uses_request_headers_when_shared_state_changes_rust(
    delete_database_client,
):
    """The hook gets the headers from this delete, even if another call replaces the
    client's last-reply headers before the hook runs.

    The client still records this delete's headers, and edits the hook makes to its
    copy do not change that record.
    """
    client = delete_database_client

    class InterleavedResponseState:
        @property
        def last_response_headers(self):
            return CaseInsensitiveDict({"x-ms-activity-id": "other-call", "x-ms-request-charge": "99"})

        @last_response_headers.setter
        def last_response_headers(self, headers):
            self.published_headers = headers

    # Act as if another call replaced the client's last-reply headers first.
    from dataclasses import replace
    client._client_context = replace(client._client_context, response_state=InterleavedResponseState())
    adapter = client._adapter
    calls = []

    def hook(headers):
        assert client._client_context.response_state.last_response_headers["x-ms-activity-id"] == "other-call"
        assert headers["X-MS-ACTIVITY-ID"] == "delete-one"
        assert headers["X-MS-REQUEST-CHARGE"] == "4.24"
        calls.append(headers)
        headers["x-ms-activity-id"] = "hook-edit"

    assert _call_delete_database(client, "db1", response_hook=hook) is None
    assert len(calls) == 1
    assert client._client_context.response_state.published_headers["x-ms-activity-id"] == "delete-one"
    adapter.execute.assert_called_once()


@pytest.mark.parametrize("hook", [False, 0, "", object()], ids=["false", "zero", "empty-string", "object"])
def test_delete_database_rejects_noncallable_hook_before_sending_rust(delete_database_client, hook):
    """A hook that cannot be called raises ``TypeError`` before anything is deleted, so the error does not appear after the database is already
    gone.
    """
    client = delete_database_client
    adapter = client._adapter
    with pytest.raises(TypeError, match="delete_database response_hook must be callable or None"):
        _call_delete_database(client, "db1", response_hook=hook)
    adapter.execute.assert_not_called()


@pytest.mark.parametrize("kind", [
    "function", "method", "partial", "callable", "partial-callable", "async-generator",
])
def test_delete_database_rejects_async_hook_before_sending_rust(delete_database_client, kind):
    """An async hook raises ``TypeError`` before anything is deleted.

    This covers async functions, methods, partials, callable objects, and async
    generators. Otherwise the database would be deleted and the hook would never
    actually run.
    """
    async def hook(_headers):
        pytest.fail("An asynchronous response hook must not run")

    class AsyncHook:
        def __bool__(self):
            return False

        async def __call__(self, _headers):
            pytest.fail("An asynchronous response hook must not run")

    async def generator_hook(headers):
        pytest.fail("An asynchronous generator hook must not run")
        yield headers

    callable_hook = AsyncHook()
    hooks = {
        "function": hook,
        "method": callable_hook.__call__,
        "partial": partial(hook),
        "callable": callable_hook,
        "partial-callable": partial(callable_hook),
        "async-generator": generator_hook,
    }
    client = delete_database_client
    adapter = client._adapter
    with pytest.raises(TypeError, match="delete_database response_hook must be synchronous"):
        _call_delete_database(client, "db1", response_hook=hooks[kind])
    adapter.execute.assert_not_called()


def test_delete_database_invokes_falsey_callable_hook_rust(delete_database_client):
    """A hook object that tests as false is still a valid hook, so it runs exactly
    once. Deciding whether to call a hook by testing it as true or
    false would skip a valid hook and lose the caller's record of the delete.
    """
    class Hook:
        calls = 0

        def __bool__(self):
            return False

        def __call__(self, headers):
            assert headers["x-ms-activity-id"] == "delete-one"
            self.calls += 1

    hook = Hook()
    _call_delete_database(delete_database_client, "db1", response_hook=hook)
    assert hook.calls == 1


@pytest.mark.parametrize("error_type", [ValueError, NotImplementedError, asyncio.CancelledError])
def test_delete_database_hook_error_is_not_retried_rust(delete_database_client, error_type):
    """If the hook raises after a successful delete, the same error reaches the caller
    and the delete is not sent again.

    One request is sent and the connection's delete is not used. The
    database is already gone, so a second delete would fail with "not found" for a
    delete that worked.
    """
    client = delete_database_client
    adapter = client._adapter
    error = error_type("callback failed")
    hook = MagicMock(side_effect=error)
    with pytest.raises(error_type) as raised:
        _call_delete_database(client, "db1", response_hook=hook)
    assert raised.value is error
    hook.assert_called_once()
    adapter.execute.assert_called_once()


@pytest.mark.parametrize("error_type", [ServiceRequestError, NotImplementedError, asyncio.CancelledError])
def test_delete_database_request_error_is_not_retried_rust(delete_database_client, error_type):
    """An error while sending the delete is raised unchanged, and the delete is not
    sent again.

    A connection error is the risky case: the delete may have reached the service
    before the connection broke, so sending it again could report "not found" for a
    delete that worked. One request is sent and the hook does not run.
    """
    client = delete_database_client
    error = error_type("request failed")
    client._adapter.execute.side_effect = error
    hook = MagicMock()
    with pytest.raises(error_type) as raised:
        _call_delete_database(client, "db1", response_hook=hook)
    assert raised.value is error
    hook.assert_not_called()
    client._adapter.execute.assert_called_once()


@pytest.mark.parametrize("status", [403, 404, 412, 429, 500])
def test_delete_database_service_error_skips_hook_and_is_not_retried_rust(delete_database_client, status):
    """When the service rejects the delete, the error keeps its status code and the
    delete is not sent again.

    Covered: 403, 404, 412, 429 and 500. The request carries the ``if-match`` header
    the caller asked for, and the failed reply's activity id is recorded on the
    client so it can be given to support.

    The hook does not run, because nothing was deleted. Sending a failed conditional
    delete again would be risky: the condition could pass the second time and delete
    a database the caller meant to protect.
    """
    client = delete_database_client
    client._adapter.responses = [BackendResponse(
        status_code=status,
        headers=CaseInsensitiveDict({"x-ms-activity-id": "failed-delete"}),
        body=b'{"message":"delete failed"}',
    )]
    hook = MagicMock()
    with pytest.raises(CosmosHttpResponseError) as raised:
        _call_delete_database(
            client, "db1", etag="known-etag",
            match_condition=MatchConditions.IfNotModified, response_hook=hook,
        )
    assert raised.value.status_code == status
    assert wire_headers(client._adapter.prepared)["if-match"] == "known-etag"
    assert client._client_context.response_state.last_response_headers["x-ms-activity-id"] == "failed-delete"
    hook.assert_not_called()
    client._adapter.execute.assert_called_once()


@pytest.mark.parametrize(
    "kwargs, expected",
    [
        ({"request_options": {"timeout": 10}}, "pass timeout directly as a keyword argument"),
        ({"feed_options": {"timeout": 10}}, "pass timeout directly as a keyword argument"),
        ({"connection_timeout": 1}, "ConnectionPoolOptions.connection_timeout"),
        ({"unknown_option": True}, "unknown_option"),
    ],
)
def test_delete_database_unsupported_options_are_rejected_rust(delete_database_client, kwargs, expected):
    """Options the SDK cannot apply to a delete raise ``TypeError`` instead of being
    ignored.

    The cases are a timeout given only in ``request_options``,
    ``connection_timeout``, and an unknown keyword. Bad timeout values are covered
    by the next test. No request is sent and the hook does not run.
    """
    client = delete_database_client
    hook = MagicMock()
    with pytest.raises(TypeError, match="delete_database") as error:
        _call_delete_database(client, "db1", response_hook=hook, **kwargs)
    assert expected in str(error.value)
    for name in ("request_options", "feed_options"):
        if name in kwargs:
            assert kwargs[name] == {"timeout": 10}
    hook.assert_not_called()
    client._adapter.execute.assert_not_called()


@pytest.mark.parametrize("header", ["Accept", "Cache-Control", "user-agent", "X-MS-VERSION"])
def test_delete_database_passes_on_standard_initial_headers_rust(delete_database_client, header):
    """Standard headers such as ``User-Agent`` or ``x-ms-version`` in
    ``initial_headers`` are passed on with the delete instead of being rejected.
    """
    client = delete_database_client
    assert _call_delete_database(client, "db1", initial_headers={header: "custom"}) is None
    client._adapter.execute.assert_called_once()
    assert wire_headers(client._adapter.prepared)[header.lower()] == "custom"


@pytest.mark.parametrize(
    "timeout",
    [False, True, 0, -1, 0.5, "10", float("nan"), float("inf"), -float("inf"),
     2**64 - 1, 2**64, 10**400],
    ids=["false", "true", "zero", "negative", "subsecond", "string", "nan", "inf",
         "negative-inf", "rounds-out-of-range", "out-of-range", "overflow"],
)
def test_delete_database_rejects_invalid_timeout_before_sending_rust(delete_database_client, timeout):
    """Bad timeout values raise an error before any request is sent, and the hook
    does not run. A timeout must be a number of seconds from 1 up to, but not
    including, 2**64. Booleans and strings are the wrong type, so they raise
    ``TypeError``. Numbers out of range raise ``ValueError``.
    """
    client = delete_database_client
    hook = MagicMock()
    if isinstance(timeout, (bool, str)):
        error, message = TypeError, r"timeout must be None or a number of seconds, not"
    else:
        error, message = ValueError, r"timeout must be a finite number of seconds >= 1 and < 2\*\*64"
    with pytest.raises(error, match=message):
        _call_delete_database(client, "db1", timeout=timeout, response_hook=hook)
    hook.assert_not_called()
    client._adapter.execute.assert_not_called()


@pytest.mark.parametrize("timeout", [None, 1, 3.5, float(2**64 - 2048)])
def test_delete_database_preserves_supported_deadlines_and_options_rust(delete_database_client, timeout):
    """Supported options reach the delete request unchanged, and a successful delete
    returns ``None``.

    The request carries the caller's header and throughput bucket. The timeout
    setting is present only when the caller supplies a value. One request is sent.
    """
    client = delete_database_client
    assert _call_delete_database(
        client, "db1", timeout=timeout, throughput_bucket=7,
        initial_headers={"x-my-app": "catalog-service"},
    ) is None
    prepared = client._adapter.prepared
    assert wire_headers(prepared)["x-ms-cosmos-throughput-bucket"] == '7'
    assert wire_headers(prepared)["x-my-app"] == "catalog-service"
    if timeout is None:
        assert "timeout_seconds" not in settings_options(prepared)
    else:
        assert settings_options(prepared)["timeout_seconds"] == timeout
    client._adapter.execute.assert_called_once()


@pytest.mark.parametrize(
    "kwargs, expected",
    [
        ({}, {}),
        ({"etag": "v1", "match_condition": MatchConditions.IfNotModified}, {"If-Match": "v1"}),
        ({"match_condition": MatchConditions.IfPresent}, {"If-Match": "*"}),
        ({"etag": "unused", "match_condition": MatchConditions.IfPresent}, {"If-Match": "*"}),
        ({"if_match": "v1"}, {"If-Match": "v1"}),
    ],
)
def test_delete_database_preserves_conditional_headers_on_both_request_paths_rust(
    delete_database_client, kwargs, expected
):
    """Conditional delete arguments become the expected headers.

    An etag with ``IfNotModified`` becomes ``If-Match``. ``IfPresent`` becomes the
    ``*`` form, and any etag passed with it is ignored. The ``if_match`` argument
    is sent as given, and no warning is raised.

    These conditions protect a caller from deleting a database that changed since
    they last read it.
    """
    client = delete_database_client
    adapter = client._adapter
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        assert _call_delete_database(client, "db1", **kwargs) is None
    assert caught == []
    adapter.execute.assert_called_once()
    headers = wire_headers(adapter.prepared)
    assert {
        key.lower(): value for key, value in headers.items()
        if key.lower() in ("if-match", "if-none-match")
    } == {key.lower(): value for key, value in expected.items()}


@pytest.mark.parametrize(
    "kwargs",
    [
        {"etag": "v1", "match_condition": MatchConditions.IfModified},
        {"match_condition": MatchConditions.IfMissing},
        {"etag": "unused", "match_condition": MatchConditions.IfMissing},
        {"if_none_match": "v1"},
    ],
)
def test_delete_database_rejects_if_none_match_before_sending_rust(delete_database_client, kwargs):
    """Deleting a database supports only If-Match, so If-None-Match fails before
    any request is sent and the hook does not run.
    """
    client = delete_database_client
    hook = MagicMock()
    with pytest.raises(TypeError, match=r"delete_database\(\) does not support If-None-Match conditions"):
        _call_delete_database(client, "db1", response_hook=hook, **kwargs)
    hook.assert_not_called()
    client._adapter.execute.assert_not_called()


@pytest.mark.parametrize(
    "kwargs, error",
    [
        ({"etag": "v1"}, ValueError),
        ({"match_condition": MatchConditions.IfNotModified}, ValueError),
        ({"match_condition": MatchConditions.IfModified}, ValueError),
        ({"etag": "", "match_condition": MatchConditions.IfNotModified}, ValueError),
        ({"etag": "v1", "match_condition": "invalid"}, TypeError),
    ],
)
def test_delete_database_invalid_conditions_fail_before_sending_rust(
    delete_database_client, kwargs, error
):
    """Incomplete or invalid conditional arguments stop the delete on both request
    paths.

    An etag with no condition, an etag-based condition with no etag, or an empty
    etag raises ``ValueError``. A condition that is not a ``MatchConditions`` value
    raises ``TypeError``.

    Sending any of these would delete the database without the check the caller
    expected. No request is sent and the hook does not run.
    """
    client = delete_database_client
    adapter = client._adapter
    hook = MagicMock()
    with pytest.raises(error):
        _call_delete_database(client, "db1", response_hook=hook, **kwargs)
    hook.assert_not_called()
    adapter.execute.assert_not_called()


@pytest.mark.parametrize("name", ["delete_database", "delete_database_async"])
@pytest.mark.parametrize("remaining", [None, 0.125, 1.0])
@pytest.mark.parametrize("include_attempts", [False, True])
def test_delete_low_level_function_rejects_text_handle_rust(name, remaining, include_attempts):
    """The low-level delete functions refuse a plain string in place of a real client
    handle, with or without a time limit. Their ``include_attempts`` option is off
    by default.
    """
    from azure.cosmos import _rust

    prepared = build_delete_database_prepared("dbs/sales", {})
    function = getattr(_rust, name)
    assert inspect.signature(function).parameters["include_attempts"].default is False
    with pytest.raises(TypeError, match="_DriverHandle"):
        function(
            "unregistered-delete-test-handle", prepared, timeout_seconds=remaining, include_attempts=include_attempts
        )


@pytest.mark.parametrize("name", ["delete_database", "delete_database_async"])
@pytest.mark.parametrize("remaining", [0, -1, float("inf"), float("nan")])
def test_delete_low_level_function_checks_handle_before_timeout_rust(name, remaining):
    """The low-level delete functions check the client handle before the time limit, so
    a bad handle is reported even when the time limit is also invalid.
    """
    from azure.cosmos import _rust

    prepared = build_delete_database_prepared("dbs/sales", {})
    with pytest.raises(TypeError, match="_DriverHandle"):
        getattr(_rust, name)("unregistered-delete-test-handle", prepared, timeout_seconds=remaining)


@pytest.mark.parametrize("setup_seconds", [0.75, 1.25])
def test_delete_client_setup_counts_against_timeout_rust(real_adapter_client, monkeypatch, setup_seconds):
    """Time the client spends getting ready on first use counts against the caller's
    timeout.

    The timeout is one second and the clock is fixed. If setup takes 0.75 seconds,
    the request is sent with the 0.25 seconds left. If setup takes 1.25 seconds,
    ``CosmosClientTimeoutError`` is raised, no request is sent, and the hook does
    not run.
    """
    from azure.cosmos._backend import binding_adapter as sync_adapter_module
    from azure.cosmos.aio._backend import binding_adapter as async_adapter_module
    from azure.cosmos import _operation_deadline
    from azure.cosmos.exceptions import CosmosClientTimeoutError

    client = real_adapter_client
    is_async = isinstance(client, AsyncCosmosClient)
    module = async_adapter_module if is_async else sync_adapter_module
    clock = [100.0]
    monkeypatch.setattr(_operation_deadline.time, "monotonic", lambda: clock[0])
    response = (204, 0, {"x-ms-request-charge": "1"}, b"", None)
    fake_delete = AsyncMock(return_value=response) if is_async else MagicMock(return_value=response)
    monkeypatch.setattr(module, "_rust_module", SimpleNamespace(
        delete_database=fake_delete, delete_database_async=fake_delete,
    ))

    def setup(*, deadline=None):
        assert deadline == (None if is_async else 101.0)
        clock[0] += setup_seconds
        return "fake-handle"

    monkeypatch.setattr(
        client._adapter, "_ensure_driver_handle", AsyncMock(side_effect=setup) if is_async else setup,
    )
    hook = MagicMock()
    if setup_seconds > 1:
        with pytest.raises(CosmosClientTimeoutError):
            _call_delete_database(client, "sales", timeout=1, response_hook=hook)
        fake_delete.assert_not_called()
        hook.assert_not_called()
    else:
        assert _call_delete_database(client, "sales", timeout=1, response_hook=hook) is None
        fake_delete.assert_called_once()
        assert fake_delete.call_args.kwargs["timeout_seconds"] == pytest.approx(0.25)
        hook.assert_called_once()


def test_delete_database_is_registered_as_single_response_operation_rust():
    """Delete database is mapped to its own lower-level ``delete_database`` call."""
    assert OP_TO_BINDING_FUNCTION_NAME[OP_DELETE_DATABASE] == "delete_database"


@pytest.mark.parametrize(
    "database_link,expected_id",
    [
        ("dbs/db1", "db1"),
        ("dbs/db1/", "db1"),
        ("/dbs/db1/", "db1"),
        ("dbs/my db", "my db"),
    ],
)
def test_delete_database_prepared_derives_the_id_from_the_link_rust(database_link, expected_id):
    """The delete request carries the database name taken from the ``dbs/{id}`` link.

    Leading and trailing slashes are ignored and spaces in the name are kept, so
    every accepted link form names the same database.
    """
    prepared = build_delete_database_prepared(database_link, {})

    assert prepared.op == OP_DELETE_DATABASE
    assert prepared.item_id == expected_id
    assert prepared.body_bytes == b""
    assert prepared.container_link == ""
    assert partition_key_header_text(prepared) == "[]"


@pytest.mark.parametrize("database_link", ["dbs/", "dbs", "/dbs/", ""])
def test_delete_database_prepared_rejects_a_link_with_no_id_rust(database_link):
    """A link with no database name raises ``ValueError`` before any request is built,
    instead of sending a request that fails later with a different error.
    """
    with pytest.raises(ValueError, match="Failed Parsing ResourceID from link"):
        build_delete_database_prepared(database_link, {})


def test_delete_database_prepared_drops_session_token_and_container_id_rust():
    """A database belongs to the account, so the delete request does not carry a
    session token or the container resource id. Other options the caller set, such
    as the throughput bucket and timeout, are kept.
    """
    prepared = build_delete_database_prepared(
        "dbs/db1",
        {
            "sessionToken": "session",
            Constants.ContainerRID: "rid1",
            "throughputBucket": 7,
        },
        kwargs={"timeout": 3.5},
    )

    assert "sessionToken" not in wire_headers(prepared)
    assert Constants.ContainerRID not in wire_headers(prepared)
    assert wire_headers(prepared)["x-ms-cosmos-throughput-bucket"] == '7'
    assert settings_options(prepared)["timeout_seconds"] == 3.5


def test_sync_helper_deletes_database_and_records_headers_rust():
    """The sync helper sends the delete, records the reply headers on the client, and
    returns ``None``. A 204 reply with no body counts as success.
    """
    connection = SimpleNamespace(
        last_response_headers={},
    )
    fake_adapter = _FakeBackend(_deleted_response())

    result = DatabaseHelper(CosmosClientContext(fake_adapter, response_state=connection)).delete_database(
        "dbs/db1",
        {"throughputBucket": 7},
        kwargs={"timeout": 3.5},
    )

    assert result is None
    assert fake_adapter.prepared.op == OP_DELETE_DATABASE
    assert fake_adapter.prepared.item_id == "db1"
    assert wire_headers(fake_adapter.prepared)["x-ms-cosmos-throughput-bucket"] == '7'
    assert connection.last_response_headers["x-ms-request-charge"] == "4.24"


def test_sync_delete_database_raises_not_found_for_a_missing_database_rust():
    """A 404 reply raises ``CosmosResourceNotFoundError``. The reply is still checked
    even though a delete returns nothing, so a failed delete is not reported as a
    success.
    """
    connection = SimpleNamespace(
        last_response_headers={},
    )
    fake_adapter = _FakeBackend(
        BackendResponse(
            status_code=404,
            headers=CaseInsensitiveDict({}),
            body=b'{"message":"Resource Not Found"}',
        )
    )

    with pytest.raises(CosmosResourceNotFoundError):
        DatabaseHelper(CosmosClientContext(fake_adapter, response_state=connection)).delete_database("dbs/db1", {})


def test_async_helper_deletes_database_and_records_headers_rust():
    """The async helper sends the delete, records the reply headers on the client, and
    returns ``None`` without using the connection's delete.
    """
    async def run():
        connection = SimpleNamespace(
            last_response_headers={},
        )
        fake_adapter = _AsyncFakeBackend(_deleted_response())

        result = await AsyncDatabaseHelper(CosmosClientContext(fake_adapter, response_state=connection)).delete_database(
            "dbs/db1",
            {"throughputBucket": 7},
            kwargs={"timeout": 3.5},
        )

        assert result is None
        assert fake_adapter.prepared.op == OP_DELETE_DATABASE
        assert fake_adapter.prepared.item_id == "db1"
        assert connection.last_response_headers["x-ms-request-charge"] == "4.24"

    asyncio.run(run())


@pytest.mark.parametrize(
    "database_argument",
    ["db1", {"id": "db1", "_self": "dbs/db1/"}],
    ids=["name", "properties"],
)
def test_public_sync_delete_database_accepts_name_or_properties_rust(database_argument):
    """``delete_database`` accepts the database name or its properties dictionary, and
    both delete the same database. The proxy form is tested next.
    """
    client = object.__new__(CosmosClient)
    client._response_state = SimpleNamespace(
        last_response_headers={},
    )
    fake_adapter = _FakeBackend(_deleted_response())
    client._adapter = fake_adapter
    client._client_context = CosmosClientContext(fake_adapter)

    assert client.delete_database(database_argument) is None
    assert fake_adapter.prepared.op == OP_DELETE_DATABASE
    assert fake_adapter.prepared.item_id == "db1"


def test_public_sync_delete_database_accepts_a_proxy_rust():
    """``delete_database`` also accepts a ``DatabaseProxy`` and deletes the database it
    names.
    """
    client = object.__new__(CosmosClient)
    client._response_state = SimpleNamespace(
        last_response_headers={},
    )
    fake_adapter = _FakeBackend(_deleted_response())
    client._adapter = fake_adapter
    client._client_context = CosmosClientContext(fake_adapter)

    client.delete_database(DatabaseProxy(client._response_state, "db1"))

    assert fake_adapter.prepared.item_id == "db1"


def test_public_sync_delete_database_fires_response_hook_with_headers_only_rust():
    """The public delete hook gets only the headers, because a delete reply has no
    body.
    """
    client = object.__new__(CosmosClient)
    client._response_state = SimpleNamespace(
        last_response_headers={},
    )
    client._adapter = _FakeBackend(_deleted_response())
    client._client_context = CosmosClientContext(client._adapter)
    hook_calls = []

    client.delete_database("db1", response_hook=lambda headers: hook_calls.append(headers))

    assert len(hook_calls) == 1
    assert hook_calls[0]["x-ms-request-charge"] == "4.24"


def test_sync_delete_database_preserves_access_conditions_without_warnings_rust():
    """A conditional delete keeps its ``if-match`` header, raises no warnings, and
    sends no session token.
    """
    client = object.__new__(CosmosClient)
    client._response_state = SimpleNamespace(
        last_response_headers={},
    )
    fake_adapter = _FakeBackend(_deleted_response())
    client._adapter = fake_adapter
    client._client_context = CosmosClientContext(fake_adapter)

    with warnings.catch_warnings(record=True) as warnings_seen:
        warnings.simplefilter("always")
        client.delete_database(
            "db1",
            etag="etag",
            match_condition=MatchConditions.IfNotModified,
        )

    assert warnings_seen == []
    prepared = fake_adapter.prepared
    assert prepared is not None
    assert prepared.item_id == "db1"
    assert wire_headers(prepared)["if-match"] == "etag"
    assert "sessionToken" not in wire_headers(prepared)
    assert "x-ms-session-token" not in wire_headers(prepared)


def test_sync_delete_database_preserves_wildcard_condition_rust():
    """With ``IfPresent``, an extra etag is ignored and the request still carries ``if-
    match: *``. No warning is raised and the connection's delete is not used.
    """
    client = object.__new__(CosmosClient)
    client._response_state = SimpleNamespace(
        last_response_headers={},
    )
    fake_adapter = _FakeBackend(_deleted_response())
    client._adapter = fake_adapter
    client._client_context = CosmosClientContext(fake_adapter)

    with warnings.catch_warnings(record=True) as warnings_seen:
        warnings.simplefilter("always")
        client.delete_database(
            "db1",
            etag="etag",
            match_condition=MatchConditions.IfPresent,
        )

    assert warnings_seen == []
    assert wire_headers(fake_adapter.prepared)["if-match"] == "*"


def test_async_delete_database_preserves_access_conditions_without_warnings_rust():
    """The async delete keeps its ``if-match`` header, raises no warnings, and sends no
    session token.
    """
    async def run():
        client = object.__new__(AsyncCosmosClient)
        client._response_state = SimpleNamespace(
            last_response_headers={},
        )
        fake_adapter = _AsyncFakeBackend(_deleted_response())
        client._adapter = fake_adapter
        client._client_context = CosmosClientContext(fake_adapter)

        with warnings.catch_warnings(record=True) as warnings_seen:
            warnings.simplefilter("always")
            await client.delete_database(
                "db1",
                etag="etag",
                match_condition=MatchConditions.IfNotModified,
            )

        assert warnings_seen == []
        prepared = fake_adapter.prepared
        assert prepared is not None
        assert prepared.item_id == "db1"
        assert wire_headers(prepared)["if-match"] == "etag"
        assert "sessionToken" not in wire_headers(prepared)
        assert "x-ms-session-token" not in wire_headers(prepared)

    asyncio.run(run())
