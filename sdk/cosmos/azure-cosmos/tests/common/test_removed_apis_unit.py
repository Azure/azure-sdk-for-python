# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Unit tests for the public APIs this version of the SDK removed.

The removed APIs are users and permissions, stored procedures, triggers and
user-defined functions, conflicts, read_offer, is_system_key,
get_database_account, RecordDiagnostics, the proxy and SSL settings, the read timeout settings
on ConnectionPolicy, the client options that control parallel requests to
other regions, and the response_hook, logger and logging_enable keywords. Looking up a removed
member raises AttributeError that says why it is gone and what to use instead. Passing a removed
keyword raises TypeError that says how to read the response headers instead. No test contacts a
Cosmos DB account.
"""

import ast
import asyncio
import importlib
import inspect
import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import threading
from types import SimpleNamespace
import typing
from unittest.mock import AsyncMock, MagicMock

import pytest

from azure.cosmos import ConnectionRetryPolicy, CosmosClient, PartitionKey, ThroughputProperties, exceptions
from azure.cosmos._backend.item_client import _Response
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from azure.cosmos.aio._container import ContainerProxy as AsyncContainerProxy
from azure.cosmos.aio._database import DatabaseProxy as AsyncDatabaseProxy
from azure.cosmos.container import ContainerProxy
from azure.cosmos.documents import ConnectionPolicy
from azure.cosmos.database import DatabaseProxy
from azure.cosmos.http_constants import HttpHeaders, ResourceType
from azure.cosmos._helpers._removed_attributes import (
    DELETE_HEADERS, PAGER_HEADERS, PROPERTIES_HEADERS, RESULT_HEADERS,
)
from azure.cosmos.partition_key import NonePartitionKeyValue, NullPartitionKeyValue, _Empty, _Undefined


def finish(result):
    """Run the result to completion if it can be awaited, otherwise return it."""
    return asyncio.run(result) if inspect.isawaitable(result) else result


@pytest.fixture(name="api", params=[False, True], ids=["sync", "async"])
def api_case(request):
    """Container and database objects for a sync or async client. The connection is
    a mock, so anything a test does with it shows up in its calls.
    """
    asynchronous = request.param
    connection = MagicMock()
    container = (AsyncContainerProxy if asynchronous else ContainerProxy)(connection, "dbs/sales", "orders")
    database = (AsyncDatabaseProxy if asynchronous else DatabaseProxy)(connection, "sales")
    connection.reset_mock()
    return SimpleNamespace(
        asynchronous=asynchronous, connection=connection, container=container, database=database,
    )


_USERS = "Cosmos DB users and permissions are not supported in this version of the SDK."
_OFFER = "It was removed in this version of the SDK. Use get_throughput() instead."
_CONFLICTS = "Conflict APIs are not available in this preview. They are planned for general availability."
REMOVED_MEMBERS = [
    ("client", "get_database_account",
     "Account settings are not part of this client. Read them through the Azure management API, "
     "for example with the azure-mgmt-cosmosdb package."),
    ("database", "read_offer", _OFFER),
    *[("database", name, _USERS) for name in (
        "get_user_client", "list_users", "query_users", "create_user", "upsert_user", "replace_user", "delete_user",
    )],
    ("container", "scripts",
     "Stored procedures, triggers, and user-defined functions are not supported in this version of the SDK."),
    ("container", "is_system_key",
     "Containers with a system-defined partition key are not supported in this version of the SDK. "
     'To check a container, use container.read()["partitionKey"].get("systemKey", False).'),
    ("container", "read_offer", _OFFER),
    *[("container", name, _CONFLICTS) for name in (
        "list_conflicts", "query_conflicts", "get_conflict", "delete_conflict",
    )],
]


def _target(api, kind):
    """Return the client, database or container for the sync or async case."""
    if kind == "client":
        client_type = AsyncCosmosClient if api.asynchronous else CosmosClient
        return client_type.__new__(client_type)
    return getattr(api, kind)


@pytest.mark.parametrize("kind,name,reason", REMOVED_MEMBERS)
def test_removed_member_error_says_why(api, kind, name, reason):
    """Looking up a removed member raises AttributeError that says why it is gone
    and what to use instead. hasattr and getattr with a default still behave as
    for any missing attribute, and nothing is sent.
    """
    target = _target(api, kind)
    if api.asynchronous and name == "is_system_key":
        # The async client must await read().
        reason = reason.replace("container.read()", "(await container.read())")
    with pytest.raises(AttributeError) as error:
        getattr(target, name)

    assert str(error.value) == f"'{type(target).__name__}' object has no attribute '{name}'. {reason}"
    assert error.value.name is None, "a 'Did you mean' hint would point at an unrelated member"
    assert not hasattr(target, name)
    assert getattr(target, name, "default") == "default"
    assert api.connection.mock_calls == []


@pytest.mark.parametrize("kind", ["client", "database", "container"])
def test_misspelled_member_keeps_the_usual_error(api, kind):
    """A misspelled name gets Python's usual message with nothing added, and keeps
    the name so Python can suggest the right one.
    """
    target = _target(api, kind)
    with pytest.raises(AttributeError) as error:
        getattr(target, "reed_item")

    assert str(error.value) == f"'{type(target).__name__}' object has no attribute 'reed_item'"
    assert error.value.name == "reed_item"
    assert error.value.obj is target


@pytest.mark.parametrize("proxy", [ContainerProxy, AsyncContainerProxy])
@pytest.mark.parametrize("name", [
    "list_conflicts", "query_conflicts", "get_conflict", "delete_conflict", "read_offer", "scripts", "is_system_key",
])
def test_removed_container_members_are_not_defined(proxy, name):
    """The container classes no longer define the removed members."""
    assert not hasattr(proxy, name)


@pytest.mark.parametrize("proxy", [DatabaseProxy, AsyncDatabaseProxy])
@pytest.mark.parametrize("name", [
    "get_user_client", "list_users", "query_users", "create_user", "upsert_user", "replace_user", "delete_user",
    "read_offer",
])
def test_removed_database_members_are_not_defined(proxy, name):
    """The database classes no longer define the removed members."""
    assert not hasattr(proxy, name)


@pytest.mark.parametrize("client", [CosmosClient, AsyncCosmosClient])
@pytest.mark.parametrize("name", ["get_database_account", "_get_database_account"])
def test_account_read_is_not_defined(client, name):
    """The clients no longer have a method that reads the account."""
    assert not hasattr(client, name)


@pytest.mark.parametrize("module,names", [
    ("azure.cosmos", (
        "UserProxy", "Permission", "PermissionMode", "ScriptsProxy", "TriggerType", "TriggerOperation",
        "DatabaseAccount", "ProxyConfiguration", "SSLConfiguration",
    )),
    ("azure.cosmos.aio", ("UserProxy", "ScriptsProxy")),
    ("azure.cosmos.documents", (
        "PermissionMode", "TriggerType", "TriggerOperation", "ProxyConfiguration", "SSLConfiguration",
    )),
    ("azure.cosmos.database", ("UserProxy",)),
    ("azure.cosmos.aio._database", ("UserProxy",)),
    ("azure.cosmos.container", ("ScriptsProxy",)),
    ("azure.cosmos.aio._container", ("ScriptsProxy",)),
])
def test_removed_types_are_not_exported(module, names):
    """Removed types are not exported from public modules."""
    public_module = importlib.import_module(module)
    for name in names:
        assert not hasattr(public_module, name)
        assert name not in getattr(public_module, "__all__", ())


@pytest.mark.parametrize("module", [
    "azure.cosmos.user", "azure.cosmos.aio._user", "azure.cosmos.permission",
    "azure.cosmos.scripts", "azure.cosmos.aio._scripts",
])
def test_removed_modules_cannot_be_imported(module):
    """The user, permission and script modules can no longer be imported."""
    with pytest.raises(ModuleNotFoundError) as error:
        importlib.import_module(module)
    assert error.value.name == module


@pytest.mark.parametrize("client", [CosmosClient, AsyncCosmosClient])
@pytest.mark.parametrize("field", [
    "ReadTimeout", "RecoveryReadTimeout", "DBAReadTimeout",
    "ProxyConfiguration", "SSLConfiguration", "DisableSSLVerification",
])
@pytest.mark.parametrize("value", [None, False, 30])
def test_removed_policy_fields_are_refused(client, field, value):
    """A ConnectionPolicy that sets a removed field is refused with any value,
    even None. The error names the field, and the caller's policy keeps its value.
    """
    policy = ConnectionPolicy()
    setattr(policy, field, value)
    with pytest.raises(TypeError, match=rf"connection_policy\.{field} has been removed"):
        client("https://contoso.invalid", "ZmFrZQ==", connection_policy=policy)
    assert getattr(policy, field) is value


@pytest.mark.parametrize("client,keyword", [
    (CosmosClient, "availability_strategy_executor"),
    (AsyncCosmosClient, "availability_strategy_max_concurrency"),
])
@pytest.mark.parametrize("value", [None, 0, 2])
def test_parallel_request_options_are_refused(client, keyword, value):
    """The client options that controlled parallel requests to other regions are
    refused with any value, even None. The SDK now manages those requests itself.
    """
    with pytest.raises(TypeError, match=f"{keyword} is not supported by this SDK"):
        client("https://contoso.invalid", "ZmFrZQ==", **{keyword: value})


def test_removed_constants_are_gone():
    """The User, Permission and Conflict resource types and the resource token
    expiry header are removed.
    """
    assert not hasattr(ResourceType, "User")
    assert not hasattr(ResourceType, "Permission")
    assert not hasattr(ResourceType, "Conflict")
    assert not hasattr(HttpHeaders, "ResourceTokenExpiry")


@pytest.mark.parametrize("definition,expected", [
    ({"paths": ["/customerId"], "kind": "Hash"}, _Undefined),
    ({"paths": ["/customerId"], "kind": "Hash", "systemKey": False}, _Undefined),
    ({"paths": ["/customerId"], "kind": "Hash", "systemKey": True}, _Empty),
])
def test_missing_partition_key_value_reads_container_properties(api, monkeypatch, definition, expected):
    """A missing partition key value (NonePartitionKeyValue) reads the container
    properties once. The value becomes empty for a system key and undefined otherwise.
    """
    properties = (AsyncMock if api.asynchronous else MagicMock)(return_value={"partitionKey": definition})
    monkeypatch.setattr(api.container, "_get_properties", properties)
    assert isinstance(finish(api.container._set_partition_key(NonePartitionKeyValue)), expected)
    if api.asynchronous:
        properties.assert_awaited_once_with()
    else:
        properties.assert_called_once_with()


def test_missing_partition_key_value_passes_on_a_failed_read(api, monkeypatch):
    """If reading the container properties fails, the same error reaches the caller."""
    error = RuntimeError("container properties unavailable")
    properties = (AsyncMock if api.asynchronous else MagicMock)(side_effect=error)
    monkeypatch.setattr(api.container, "_get_properties", properties)
    with pytest.raises(RuntimeError) as raised:
        finish(api.container._set_partition_key(NonePartitionKeyValue))
    assert raised.value is error


@pytest.mark.parametrize("value,expected", [
    (NullPartitionKeyValue, None),
    ("customer-17", "customer-17"),
    (["customer-17", "west"], ["customer-17", "west"]),
])
def test_given_partition_key_values_skip_container_properties(api, monkeypatch, value, expected):
    """A given partition key value is returned without reading the container
    properties. NullPartitionKeyValue becomes None.
    """
    properties = (AsyncMock if api.asynchronous else MagicMock)()
    monkeypatch.setattr(api.container, "_get_properties", properties)
    assert finish(api.container._set_partition_key(value)) == expected
    properties.assert_not_called()


def test_record_diagnostics_lookup_points_to_response_headers():
    """RecordDiagnostics needed response_hook. Looking it up now says how to read response headers instead."""
    diagnostics = importlib.import_module("azure.cosmos.diagnostics")
    with pytest.raises(AttributeError, match=r"RecordDiagnostics was removed.*get_response_headers\(\)"):
        getattr(diagnostics, "RecordDiagnostics")
    with pytest.raises(AttributeError, match="has no attribute missing_name"):
        getattr(diagnostics, "missing_name")


CLIENT_URL = "https://localhost:1/"
CLIENT_KEY = "a2V5"

# Every public method that sends a request, with arguments that let it start, and the guidance it gives.
OPERATIONS = [
    ("client", "create_database", ("sales",), {}, PROPERTIES_HEADERS),
    ("client", "create_database_if_not_exists", ("sales",), {}, PROPERTIES_HEADERS),
    ("client", "delete_database", ("sales",), {}, DELETE_HEADERS),
    ("client", "list_databases", (), {}, PAGER_HEADERS),
    ("client", "query_databases", ("SELECT * FROM r",), {}, PAGER_HEADERS),
    ("database", "create_container", ("orders",), {}, PROPERTIES_HEADERS),
    ("database", "create_container_if_not_exists", ("orders",), {}, PROPERTIES_HEADERS),
    ("database", "replace_container", ("orders",), {}, PROPERTIES_HEADERS),
    ("database", "delete_container", ("orders",), {}, DELETE_HEADERS),
    ("database", "list_containers", (), {}, PAGER_HEADERS),
    ("database", "query_containers", ("SELECT * FROM r",), {}, PAGER_HEADERS),
    ("database", "read", (), {}, RESULT_HEADERS),
    ("database", "get_throughput", (), {}, RESULT_HEADERS),
    ("database", "replace_throughput", (400,), {}, RESULT_HEADERS),
    ("container", "read", (), {}, RESULT_HEADERS),
    ("container", "get_throughput", (), {}, RESULT_HEADERS),
    ("container", "replace_throughput", (400,), {}, RESULT_HEADERS),
    ("container", "create_item", ({"id": "1"},), {}, RESULT_HEADERS),
    ("container", "upsert_item", ({"id": "1"},), {}, RESULT_HEADERS),
    ("container", "replace_item", ("1", {"id": "1"}), {}, RESULT_HEADERS),
    ("container", "patch_item", ("1", "1"), {"patch_operations": []}, RESULT_HEADERS),
    ("container", "read_item", ("1", "1"), {}, RESULT_HEADERS),
    ("container", "read_items", ([("1", "1")],), {}, RESULT_HEADERS),
    ("container", "execute_item_batch", ([("read", ("1",))],), {"partition_key": "1"}, RESULT_HEADERS),
    ("container", "delete_item", ("1", "1"), {}, DELETE_HEADERS),
    ("container", "delete_all_items_by_partition_key", ("1",), {}, DELETE_HEADERS),
    ("container", "query_items", ("SELECT * FROM c",), {}, PAGER_HEADERS),
    ("container", "query_items_change_feed", (), {}, PAGER_HEADERS),
    ("container", "read_all_items", (), {}, PAGER_HEADERS),
    ("container", "read_feed_ranges", (), {}, PAGER_HEADERS),
]

# Public methods that never accepted these keywords. Their signatures have no **kwargs, so Python refuses them.
NEVER_OFFERED = {
    "client": {"close", "get_database_client"},
    "database": {"get_container_client"},
    "container": {
        "feed_range_from_partition_key", "get_latest_session_token", "is_feed_range_subset", "semantic_rerank",
    },
}

_CLASSES = {
    "client": (CosmosClient, AsyncCosmosClient),
    "database": (DatabaseProxy, AsyncDatabaseProxy),
    "container": (ContainerProxy, AsyncContainerProxy),
}


@pytest.mark.parametrize("factory,args", [
    (PartitionKey, ("/pk",)), (ThroughputProperties, (400,)), (ConnectionRetryPolicy, ()),
])
def test_configuration_rejects_undeclared_keywords(factory, args):
    with pytest.raises(TypeError, match="timout"):
        factory(*args, timout=1)


def test_connection_retry_policy_preserves_zero_and_omits_none():
    policy = ConnectionRetryPolicy(retry_total=0, retry_read=None, timeout=12)
    assert policy.total_retries == 0
    assert policy.read_retries == ConnectionRetryPolicy().read_retries
    assert policy.timeout == 12


@pytest.mark.parametrize("method,args", [
    ("feed_range_from_partition_key", ("pk",)),
    ("is_feed_range_subset", ({}, {})),
    ("semantic_rerank", ()),
])
def test_tracing_cannot_consume_undeclared_keywords(api, method, args):
    with pytest.raises(TypeError, match="merge_span"):
        finish(getattr(api.container, method)(*args, merge_span=True))
    assert not api.connection.mock_calls


@pytest.mark.parametrize("kind", sorted(_CLASSES))
def test_every_public_method_is_listed(kind):
    """Each public method either refuses the removed keywords with guidance, or never accepted them."""
    refusing = {name for owner, name, _, _, _ in OPERATIONS if owner == kind}
    for cls in _CLASSES[kind]:
        public = {name for name, _ in inspect.getmembers(cls, inspect.isfunction) if not name.startswith("_")}
        assert public == refusing | NEVER_OFFERED[kind], cls


@pytest.mark.parametrize("kind", sorted(_CLASSES))
def test_sync_and_async_declare_the_same_options(kind):
    sync, asynchronous = _CLASSES[kind]
    names = {name for name, _ in inspect.getmembers(sync, callable) if not name.startswith("_")}
    for name in names | {"__init__"}:
        signatures = [inspect.signature(getattr(cls, name)).parameters for cls in (sync, asynchronous)]
        for parameters in signatures:
            assert not any(p.kind in (p.VAR_POSITIONAL, p.VAR_KEYWORD) for p in parameters.values()), name
        assert {k: p.default for k, p in signatures[0].items()} == {
            k: p.default for k, p in signatures[1].items()
        }, name


@pytest.mark.parametrize("client", _CLASSES["client"])
def test_connection_string_factory_exposes_all_client_settings(client):
    def settings(method):
        return {k: p.default for k, p in inspect.signature(method).parameters.items() if p.kind == p.KEYWORD_ONLY}

    assert settings(client.from_connection_string) == settings(client)


@pytest.mark.parametrize("kind,name,args,kwargs,_", OPERATIONS, ids=[f"{o[0]}.{o[1]}" for o in OPERATIONS])
@pytest.mark.parametrize("key", ["request_options", "feed_options", "timout", "_resource_deadline", "merge_span"])
def test_undeclared_keywords_fail_before_dispatch(api, kind, name, args, kwargs, _, key):
    target = _target(api, kind)
    if kind == "client":
        target.client_connection = api.connection
    value = {"timeout": 1} if key.endswith("_options") else None
    with pytest.raises(TypeError, match=key):
        finish(getattr(target, name)(*args, **kwargs, **{key: value}))
    assert api.connection.mock_calls == []


@pytest.mark.parametrize("kind,name,args,kwargs,replacement", OPERATIONS, ids=[f"{o[0]}.{o[1]}" for o in OPERATIONS])
@pytest.mark.parametrize("keyword,value", [
    ("response_hook", None), ("response_hook", lambda headers, body: None),
    ("logger", None), ("logger", logging.getLogger("removed")), ("logging_enable", False), ("logging_enable", True),
    ("enable_diagnostics_logging", True), ("diagnostics_handler", None),
], ids=["hook-none", "hook", "logger-none", "logger", "logging-off", "logging-on", "client-logging", "handler"])
def test_removed_keyword_is_refused_before_any_request(api, kind, name, args, kwargs, replacement, keyword, value):
    """The keyword is refused even when it is None or False, and the error says how to read the headers.
    Methods that return a pager refuse it when the pager is created, before any page is fetched.
    """
    target = _target(api, kind)
    if kind == "client":
        target.client_connection = api.connection
    method = getattr(target, name)
    with pytest.raises(TypeError) as caught:
        result = method(*args, **kwargs, **{keyword: value})
        if replacement is PAGER_HEADERS:
            pytest.fail(f"{name} created a pager instead of refusing {keyword}")
        finish(result)
    assert str(caught.value).startswith(f"{name} does not accept {keyword} in this version of the SDK")
    assert str(caught.value).endswith(replacement)
    assert api.connection.mock_calls == []


_HEADER_RESULTS = [(o[0], o[1]) for o in OPERATIONS if o[4] is not PROPERTIES_HEADERS]


@pytest.mark.parametrize("kind,name", _HEADER_RESULTS, ids=[f"{kind}.{name}" for kind, name in _HEADER_RESULTS])
def test_declared_return_type_has_response_headers(kind, name):
    """The type that each method declares it returns has get_response_headers(), so a type checker
    accepts the call that replaces the removed keywords. Every overload is checked where Python can list them.
    Methods that create or replace a database or container are left out: their headers come back with
    return_properties=True.
    """
    for cls in _CLASSES[kind]:
        method = getattr(cls, name)
        signatures = [method, *getattr(typing, "get_overloads", lambda _: [])(method)]
        for signature in signatures:
            returned = typing.get_type_hints(signature)["return"]
            assert hasattr(typing.get_origin(returned) or returned, "get_response_headers"), (cls, name, returned)


@pytest.mark.parametrize("client", [CosmosClient, AsyncCosmosClient])
@pytest.mark.parametrize("keyword,value", [("logging_enable", False), ("logging_enable", True)])
def test_client_refuses_logging_keywords(client, keyword, value):
    """The client does not log each response, so it refuses the keywords that turned that on."""
    with pytest.raises(TypeError, match=rf"{keyword} is not supported on CosmosClient.*get_response_headers\(\)"):
        client(CLIENT_URL, CLIENT_KEY, **{keyword: value})


@pytest.mark.parametrize("client", [CosmosClient, AsyncCosmosClient])
@pytest.mark.parametrize("value", [True, False, None])
def test_removed_diagnostics_flag_explains_logging_and_handler(client, value):
    message = "enable_diagnostics_logging was removed.*log level.*diagnostics_handler"
    with pytest.raises(TypeError, match=message):
        client(CLIENT_URL, CLIENT_KEY, enable_diagnostics_logging=value)
    with pytest.raises(TypeError, match=message):
        client.from_connection_string("unused", enable_diagnostics_logging=value)


@pytest.mark.parametrize("kind,name,args,kwargs,replacement", OPERATIONS)
def test_logging_options_are_client_only(api, kind, name, args, kwargs, replacement):
    method = getattr(_target(api, kind), name)
    for variant in (method, *getattr(typing, "get_overloads", lambda _: [])(method)):
        parameters = inspect.signature(variant).parameters
        assert not {"diagnostics_handler", "enable_diagnostics_logging", "logger", "logging_enable"}.intersection(parameters)


_SUMMARY = "diagnostics summary text"


def _delete_reply(prepared):
    """A successful delete reply. Each item gets its own charge and activity ID."""
    charge = {"a": "1.5", "b": "2.5"}[prepared.item_id]
    return 204, 0, {"x-ms-request-charge": charge, "x-ms-activity-id": f"activity-{prepared.item_id}"}, b"", _SUMMARY


def _assert_own_delete_headers(results):
    for item_id, charge, result in zip("ab", ("1.5", "2.5"), results):
        assert result == {} and not result and result is not None
        headers = result.get_response_headers()
        assert headers["x-ms-request-charge"] == charge
        assert headers["x-ms-activity-id"] == f"activity-{item_id}"
        assert "x-ms-cosmos-sdk-diagnostics" not in headers


def test_overlapping_deletes_return_their_own_headers():
    """Two deletes running at the same time on one client each return the headers of their own reply."""
    client = CosmosClient(CLIENT_URL, CLIENT_KEY)
    both_sent = threading.Barrier(2, timeout=10)

    def send_raw(connection, prepared, deadline, context, **options):
        both_sent.wait()
        return _delete_reply(prepared)

    client.client_connection.item_client._send_raw = send_raw
    container = client.get_database_client("sales").get_container_client("orders")
    with ThreadPoolExecutor(2) as pool:
        futures = [pool.submit(container.delete_item, item_id, partition_key=item_id) for item_id in "ab"]
        _assert_own_delete_headers([future.result() for future in futures])
    client.close()


def test_overlapping_deletes_return_their_own_headers_async():
    """The async client gives each of two overlapping deletes the headers of its own reply."""
    async def run():
        async with AsyncCosmosClient(CLIENT_URL, CLIENT_KEY) as client:
            sent = []
            both_sent = asyncio.Event()

            async def send_raw_async(connection, prepared, deadline, context, **options):
                sent.append(prepared.item_id)
                if len(sent) == 2:
                    both_sent.set()
                await asyncio.wait_for(both_sent.wait(), 10)
                return _delete_reply(prepared)

            client.client_connection.item_client._send_raw_async = send_raw_async
            container = client.get_database_client("sales").get_container_client("orders")
            return await asyncio.gather(*(container.delete_item(item_id, partition_key=item_id) for item_id in "ab"))

    _assert_own_delete_headers(asyncio.run(run()))


def test_failed_read_has_no_sdk_diagnostics_header():
    """An error carries the service's headers only. The SDK does not add its own diagnostics header."""
    client = CosmosClient(CLIENT_URL, CLIENT_KEY)
    client.client_connection.item_client._send_raw = lambda *args, **options: (
        404, 0, {"x-ms-activity-id": "activity-1"}, b'{"code": "NotFound", "message": "missing"}', _SUMMARY,
    )
    container = client.get_database_client("sales").get_container_client("orders")
    with pytest.raises(exceptions.CosmosResourceNotFoundError) as caught:
        container.read_item("1", partition_key="1")
    assert dict(caught.value.response.headers) == {"x-ms-activity-id": "activity-1"}
    assert dict(caught.value.headers) == {"x-ms-activity-id": "activity-1"}
    assert caught.value.diagnostics.status_code == 404
    client.close()


@pytest.mark.parametrize("status", [200, 404, 429])
def test_reply_headers_are_the_service_headers(status):
    """Every response, for items, resources, pages and feed ranges, is read the same way.
    Its headers are the ones the service sent, even when the reply also carries diagnostics text.
    """
    response = _Response((status, 0, {"x-ms-activity-id": "activity-1"}, b"", _SUMMARY))
    assert dict(response.headers) == {"x-ms-activity-id": "activity-1"}


def test_samples_do_not_use_removed_apis():
    """The samples do not use removed APIs, or the modules, options and headers
    that belonged to them.
    """
    samples = sorted((Path(__file__).resolve().parents[2] / "samples").rglob("*.py"))
    assert samples
    methods = {
        f"{operation}_{resource}"
        for operation in ("create", "upsert", "get", "read", "list", "query", "replace", "delete", "execute")
        for resource in (
            "stored_procedure", "stored_procedures", "trigger", "triggers",
            "user_defined_function", "user_defined_functions", "user", "users", "permission", "permissions",
        )
    }
    names = methods | {
        "scripts", "is_system_key", "ScriptsProxy", "TriggerType", "TriggerOperation",
        "list_conflicts", "query_conflicts", "get_conflict", "delete_conflict",
        "get_user_client", "UserProxy", "Permission", "PermissionMode",
        "read_offer", "get_database_account", "DatabaseAccount", "RecordDiagnostics",
    }
    removed_modules = {
        "azure.cosmos.scripts", "azure.cosmos.aio._scripts",
        "azure.cosmos.user", "azure.cosmos.aio._user", "azure.cosmos.permission",
    }
    options = {
        "pre_trigger_include", "post_trigger_include", "preTriggerInclude", "postTriggerInclude",
        "resource_token_expiry_seconds", "resourceTokenExpirySeconds", "response_hook",
    }
    for sample in samples:
        tree = ast.parse(sample.read_text(encoding="utf-8-sig"), filename=str(sample))
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute):
                assert node.attr not in names, (sample, node.lineno, node.attr)
            elif isinstance(node, ast.ImportFrom):
                assert node.module not in removed_modules, sample
                assert not names.intersection(alias.name for alias in node.names), sample
            elif isinstance(node, ast.Import):
                assert not removed_modules.intersection(alias.name for alias in node.names), sample
            elif isinstance(node, ast.keyword):
                assert node.arg not in options, (sample, node.lineno, node.arg)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                assert node.value not in options, (sample, node.lineno, node.value)
                assert node.value.lower() not in (
                    "x-ms-documentdb-pre-trigger-include", "x-ms-documentdb-post-trigger-include",
                    "x-ms-documentdb-expiry-seconds",
                ), (sample, node.lineno, node.value)
