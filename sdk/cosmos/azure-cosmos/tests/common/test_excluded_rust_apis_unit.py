# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Tests for APIs and options that were removed or are not supported.

Removed APIs, such as scripts, users, permissions, raw request and response hooks,
and resource-token credentials, are absent or rejected on both request paths.
Trigger options and threshold_steps_ms are rejected before anything is sent. A
client built on the old request path still accepts those options.
"""
import ast
import asyncio
import importlib
import inspect
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from azure.cosmos import CosmosClient
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from azure.cosmos.container import ContainerProxy
from azure.cosmos.aio._container import ContainerProxy as AsyncContainerProxy
from azure.cosmos.database import DatabaseProxy
from azure.cosmos.aio._database import DatabaseProxy as AsyncDatabaseProxy
from azure.cosmos._backend.legacy import LEGACY_BACKEND
from azure.cosmos.aio._backend.legacy import ASYNC_LEGACY_BACKEND
from azure.cosmos._backend.client_config import build_client_config
from azure.cosmos._backend.request_settings import ItemSettings, ResourceSettings
from azure.cosmos._availability_strategy_config import CrossRegionHedgingStrategy
from azure.cosmos._helpers._client_context import CosmosClientContext
from azure.cosmos._helpers._request_settings import build_request_headers_and_settings
from azure.cosmos.partition_key import NonePartitionKeyValue, NullPartitionKeyValue, _Undefined
from common.test_connection_free_items_unit import FakeSender, AsyncFakeSender


@pytest.mark.parametrize("proxy", [ContainerProxy, AsyncContainerProxy])
@pytest.mark.parametrize("method", ["list_conflicts", "query_conflicts", "get_conflict", "delete_conflict"])
def test_deferred_conflict_methods_absent_from_preview_rust(proxy, method):
    assert not hasattr(proxy, method)


def finish(result):
    """Run the result to completion if it can be awaited, otherwise return it."""
    return asyncio.run(result) if inspect.isawaitable(result) else result


@pytest.fixture(name="api", params=[False, True], ids=["sync", "async"])
def api_case(request):
    """Container and database objects for a sync or async client. Requests go to a fake
    sender. The old connection is a mock, so any use of the old request path shows
    up in its calls.
    """
    asynchronous = request.param
    sender = AsyncFakeSender() if asynchronous else FakeSender()
    connection = MagicMock()
    connection._backend = sender
    context = CosmosClientContext(sender)
    container = (AsyncContainerProxy if asynchronous else ContainerProxy)(
        connection, "dbs/sales", "orders", _client_context=context,
    )
    database = (AsyncDatabaseProxy if asynchronous else DatabaseProxy)(
        connection, "sales", _client_context=context,
    )
    return SimpleNamespace(
        asynchronous=asynchronous, sender=sender, connection=connection,
        container=container, database=database,
    )


ITEM_CALLS = [
    ("create_item", {"body": {"id": "order-42", "customerId": "customer-17"}}),
    ("upsert_item", {"body": {"id": "order-42", "customerId": "customer-17"}}),
    ("replace_item", {"item": "order-42", "body": {"id": "order-42"}}),
    ("read_item", {"item": "order-42", "partition_key": "customer-17"}),
    ("delete_item", {"item": "order-42", "partition_key": "customer-17"}),
    ("patch_item", {
        "item": "order-42", "partition_key": "customer-17",
        "patch_operations": [{"op": "set", "path": "/status", "value": "approved"}],
    }),
    ("query_items", {"query": "SELECT * FROM c"}),
    ("read_all_items", {}),
    ("execute_item_batch", {"batch_operations": [], "partition_key": "customer-17"}),
    ("delete_all_items_by_partition_key", {"partition_key": "customer-17"}),
]

@pytest.mark.parametrize("use_old_request_path", [False, True])
@pytest.mark.parametrize("method,arguments", ITEM_CALLS)
@pytest.mark.parametrize("option", ["raw_request_hook", "raw_response_hook"])
@pytest.mark.parametrize("nested", [None, "request_options", "feed_options", "options"])
@pytest.mark.parametrize("value", [None, False, lambda _message: None])
def test_removed_raw_hooks_never_send_on_either_request_path_rust(
    api, use_old_request_path, method, arguments, option, nested, value,
):
    """raw_request_hook and raw_response_hook are rejected on item calls on both
    request paths, both as keyword arguments and inside option dictionaries. Nothing
    is sent, and the caller's dictionary is not changed.
    """
    if use_old_request_path:
        old_adapter = ASYNC_LEGACY_BACKEND if api.asynchronous else LEGACY_BACKEND
        api.connection._backend = old_adapter
        api.container._client_context = CosmosClientContext(old_adapter)
    options = {option: value}
    kwargs = {nested: options} if nested else options
    with pytest.raises(TypeError, match=rf"{option} has been removed"):
        finish(getattr(api.container, method)(**arguments, **kwargs))
    assert api.sender.events == []
    assert api.connection.mock_calls == []
    assert options[option] is value


EXCLUDED_OPTIONS = [
    {"pre_trigger_include": "validateOrder"},
    {"post_trigger_include": None},
    {"request_options": {"preTriggerInclude": ["validateOrder"]}},
    {"feed_options": {"postTriggerInclude": "auditOrder"}},
    {"initial_headers": {"X-MS-DOCUMENTDB-PRE-TRIGGER-INCLUDE": "validateOrder"}},
    {"request_options": {"initialHeaders": {"x-ms-documentdb-post-trigger-include": "auditOrder"}}},
    {"availability_strategy": {"threshold_ms": 100, "threshold_steps_ms": 50}},
    {"request_options": {"availabilityStrategy": {"threshold_steps_ms": None}}},
]


@pytest.mark.parametrize("use_old_request_path", [False, True])
@pytest.mark.parametrize("option", ["raw_request_hook", "raw_response_hook"])
@pytest.mark.parametrize("nested", [None, "request_options", "feed_options", "options"])
@pytest.mark.parametrize("target,method,arguments", [
    ("container", "read", {}),
    ("container", "get_throughput", {}),
    ("container", "replace_throughput", {"throughput": 400}),
    ("container", "read_feed_ranges", {}),
    ("container", "read_items", {"items": [("order-42", "customer-17")]}),
    ("database", "read", {}),
    ("database", "get_throughput", {}),
    ("database", "replace_throughput", {"throughput": 400}),
    ("database", "create_container", {"id": "orders", "partition_key": {"paths": ["/id"], "kind": "Hash"}}),
    ("database", "create_container_if_not_exists", {
        "id": "orders", "partition_key": {"paths": ["/id"], "kind": "Hash"},
    }),
    ("database", "replace_container", {"container": "orders"}),
    ("database", "delete_container", {"container": "orders"}),
    ("database", "list_containers", {}),
    ("database", "query_containers", {"query": "SELECT * FROM c"}),
    ("client", "create_database", {"id": "sales"}),
    ("client", "create_database_if_not_exists", {"id": "sales"}),
    ("client", "delete_database", {"database": "sales"}),
    ("client", "list_databases", {}),
    ("client", "query_databases", {"query": "SELECT * FROM c"}),
])
def test_removed_raw_hooks_reject_resource_and_compound_calls_rust(
    api, use_old_request_path, option, nested, target, method, arguments,
):
    """The raw hooks are also rejected on container, database and client calls on both
    request paths, before anything is sent.
    """
    adapter = api.sender
    if use_old_request_path:
        adapter = ASYNC_LEGACY_BACKEND if api.asynchronous else LEGACY_BACKEND
    context = CosmosClientContext(adapter)
    api.connection._backend = adapter
    api.container._client_context = context
    api.database._client_context = context
    client = object.__new__(AsyncCosmosClient if api.asynchronous else CosmosClient)
    client.client_connection = api.connection
    client._adapter = adapter
    client._client_context = context
    proxy = client if target == "client" else getattr(api, target)
    options = {option: None}
    kwargs = {nested: options} if nested else options
    with pytest.raises(TypeError, match=rf"{option} has been removed"):
        finish(getattr(proxy, method)(**arguments, **kwargs))
    assert api.sender.events == []
    assert api.connection.mock_calls == []


@pytest.mark.parametrize("method,arguments", ITEM_CALLS)
@pytest.mark.parametrize("options", EXCLUDED_OPTIONS)
def test_excluded_options_never_send_or_fall_back_rust(api, method, arguments, options):
    """Trigger options, trigger headers and threshold_steps_ms on item calls are
    rejected before sending. The call does not switch to the old request path.
    """
    with pytest.raises(TypeError, match="not supported"):
        finish(getattr(api.container, method)(**arguments, **options))
    assert api.sender.events == []
    assert api.connection.mock_calls == []


@pytest.mark.parametrize("options", [
    {"preTriggerInclude": None},
    {"postTriggerInclude": []},
    {"x-ms-documentdb-pre-trigger-include": "validateOrder"},
    {"initialHeaders": {"X-MS-DOCUMENTDB-POST-TRIGGER-INCLUDE": "auditOrder"}},
    {"availabilityStrategy": {"threshold_steps_ms": 50}},
    {"availabilityStrategy": CrossRegionHedgingStrategy({"threshold_steps_ms": 50})},
])
def test_internal_preparation_also_rejects_excluded_options_rust(options):
    """The shared helper that turns request options into headers and settings also
    rejects trigger options and threshold_steps_ms, including the camelCase, header
    and strategy-object forms.
    """
    with pytest.raises(TypeError, match="not supported"):
        build_request_headers_and_settings(options)


@pytest.mark.parametrize("field", ["pre_triggers", "post_triggers"])
def test_typed_settings_no_longer_advertise_triggers_rust(field):
    """ItemSettings has no pre_triggers or post_triggers fields."""
    with pytest.raises(TypeError, match=field):
        ItemSettings(**{field: ("validateOrder",)})


@pytest.mark.parametrize("header", [
    "X-MS-DOCUMENTDB-PRE-TRIGGER-INCLUDE", "x-ms-documentdb-post-trigger-include",
])
def test_client_headers_cannot_reintroduce_triggers_rust(header):
    """Client headers cannot add trigger headers back, whatever their letter case."""
    with pytest.raises(TypeError, match="triggers are excluded"):
        build_client_config(headers={header: "validateOrder"})


@pytest.mark.parametrize("use_old_request_path", [False, True])
@pytest.mark.parametrize("name", ["scripts", "is_system_key"])
def test_removed_container_properties_are_absent_on_both_request_paths_rust(api, use_old_request_path, name):
    """Containers have no scripts or is_system_key property on either request path, and
    looking them up sends nothing.
    """
    if use_old_request_path:
        old_adapter = ASYNC_LEGACY_BACKEND if api.asynchronous else LEGACY_BACKEND
        api.connection._backend = old_adapter
        api.container._client_context = CosmosClientContext(old_adapter)
    assert not hasattr(type(api.container), name)
    assert not hasattr(api.container, "_scripts")
    with pytest.raises(AttributeError, match=name):
        getattr(api.container, name)
    assert api.sender.events == []
    assert api.connection.mock_calls == []


@pytest.mark.parametrize("method", [name for name, _ in ITEM_CALLS] + ["read_items"])
def test_public_item_signatures_do_not_advertise_triggers_rust(api, method):
    """Item methods do not list pre_trigger_include or post_trigger_include as
    parameters.
    """
    parameters = inspect.signature(getattr(type(api.container), method)).parameters
    assert "pre_trigger_include" not in parameters
    assert "post_trigger_include" not in parameters


def test_samples_do_not_use_removed_apis_rust():
    """The samples do not use removed APIs: stored procedures, triggers, user-defined
    functions, users, permissions, resource tokens, or the modules, options and
    headers for them.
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
        "scripts", "ScriptsProxy", "TriggerType", "TriggerOperation",
        "get_user_client", "UserProxy", "Permission", "PermissionMode",
    }
    removed_modules = {
        "azure.cosmos.scripts", "azure.cosmos.aio._scripts",
        "azure.cosmos.user", "azure.cosmos.aio._user", "azure.cosmos.permission",
    }
    options = {
        "pre_trigger_include", "post_trigger_include", "preTriggerInclude", "postTriggerInclude",
        "resourceTokens", "permissionFeed", "resource_token_expiry_seconds", "resourceTokenExpirySeconds",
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


@pytest.mark.parametrize("definition", [
    {"paths": ["/customerId"], "kind": "Hash"},
    {"paths": ["/customerId"], "kind": "Hash", "systemKey": False},
])
def test_private_missing_key_resolution_uses_metadata_rust(api, monkeypatch, definition):
    """A missing partition key value (NonePartitionKeyValue) reads the container
    properties once. When the key definition is not a system key, the value becomes
    undefined. Nothing is sent.
    """
    metadata = (AsyncMock if api.asynchronous else MagicMock)(
        return_value={"partitionKey": definition},
    )
    monkeypatch.setattr(api.container, "_get_properties", metadata)
    assert isinstance(
        finish(api.container._set_partition_key(NonePartitionKeyValue)), _Undefined,
    )
    if api.asynchronous:
        metadata.assert_awaited_once_with()
    else:
        metadata.assert_called_once_with()
    assert api.sender.events == []
    assert api.connection.mock_calls == []


def test_private_missing_key_resolution_propagates_metadata_failure_rust(api, monkeypatch):
    """If reading the container properties fails, the same error reaches the caller."""
    error = RuntimeError("container metadata unavailable")
    metadata = (AsyncMock if api.asynchronous else MagicMock)(side_effect=error)
    monkeypatch.setattr(api.container, "_get_properties", metadata)
    with pytest.raises(RuntimeError) as raised:
        finish(api.container._set_partition_key(NonePartitionKeyValue))
    assert raised.value is error
    assert api.sender.events == []
    assert api.connection.mock_calls == []


@pytest.mark.parametrize("value,expected", [
    (NullPartitionKeyValue, None),
    ("customer-17", "customer-17"),
    (["customer-17", "west"], ["customer-17", "west"]),
])
def test_private_explicit_keys_do_not_read_metadata_rust(api, monkeypatch, value, expected):
    """Explicit partition key values are returned without reading the container
    properties. NullPartitionKeyValue becomes None.
    """
    metadata = (AsyncMock if api.asynchronous else MagicMock)()
    monkeypatch.setattr(api.container, "_get_properties", metadata)
    assert finish(api.container._set_partition_key(value)) == expected
    metadata.assert_not_called()
    assert api.sender.events == []
    assert api.connection.mock_calls == []


@pytest.mark.parametrize("module,names", [
    ("azure.cosmos", ("ScriptsProxy", "TriggerType", "TriggerOperation")),
    ("azure.cosmos.aio", ("ScriptsProxy",)),
    ("azure.cosmos.container", ("ScriptsProxy",)),
    ("azure.cosmos.aio._container", ("ScriptsProxy",)),
    ("azure.cosmos.documents", ("TriggerType", "TriggerOperation")),
])
def test_scripting_types_are_not_exported_rust(module, names):
    """Script types such as ScriptsProxy and TriggerType are not exported from public
    modules.
    """
    public_module = importlib.import_module(module)
    for name in names:
        assert not hasattr(public_module, name)
        assert name not in getattr(public_module, "__all__", ())


@pytest.mark.parametrize("module", [
    "azure.cosmos.scripts", "azure.cosmos.aio._scripts",
])
def test_scripting_modules_are_removed_rust(module):
    """The script modules can no longer be imported."""
    with pytest.raises(ModuleNotFoundError) as error:
        importlib.import_module(module)
    assert error.value.name == module


@pytest.mark.parametrize("module", [
    "azure.cosmos._cosmos_client_connection",
    "azure.cosmos.aio._cosmos_client_connection_async",
])
def test_old_connection_scripting_operations_are_removed_rust(module):
    """The old connection class (CosmosClientConnection) has no stored procedure,
    trigger or user-defined function methods.
    """
    connection = importlib.import_module(module).CosmosClientConnection
    for resource in ("StoredProcedure", "Trigger", "UserDefinedFunction"):
        for operation in ("Create", "Upsert", "Read", "Replace", "Delete", "Execute"):
            assert not hasattr(connection, operation + resource)
        for operation in ("Read", "Query"):
            assert not hasattr(connection, operation + resource + "s")
    for suffix in ("Sproc", "Trigger", "UDF"):
        assert not hasattr(connection, "_GetContainerIdWithPathFor" + suffix)


@pytest.mark.parametrize("module", [
    "azure.cosmos._cosmos_client_connection",
    "azure.cosmos.aio._cosmos_client_connection_async",
])
@pytest.mark.parametrize("method", ["QueryItems", "QueryItemsChangeFeed", "_QueryChangeFeed"])
def test_old_connection_item_feed_methods_are_removed_rust(module, method):
    """The old connection class has no item query or change feed methods."""
    connection = importlib.import_module(module).CosmosClientConnection
    assert not hasattr(connection, method)


@pytest.mark.parametrize("module", [
    "azure.cosmos._change_feed.change_feed_fetcher",
    "azure.cosmos._change_feed.change_feed_iterable",
    "azure.cosmos._change_feed.aio.change_feed_fetcher",
    "azure.cosmos._change_feed.aio.change_feed_iterable",
])
def test_old_change_feed_modules_are_removed_rust(module):
    """The old change feed modules can no longer be imported."""
    with pytest.raises(ModuleNotFoundError) as error:
        importlib.import_module(module)
    assert error.value.name == module


@pytest.mark.parametrize("method", [
    "get_user_client", "list_users", "query_users", "create_user",
    "upsert_user", "replace_user", "delete_user", "_get_user_link",
])
@pytest.mark.parametrize("use_old_request_path", [False, True])
def test_user_management_is_removed_on_both_request_paths_rust(api, method, use_old_request_path):
    """Databases have no user methods on either request path, and looking them up sends
    nothing.
    """
    if use_old_request_path:
        old_adapter = ASYNC_LEGACY_BACKEND if api.asynchronous else LEGACY_BACKEND
        api.connection._backend = old_adapter
        api.database._client_context = CosmosClientContext(old_adapter)
    with pytest.raises(AttributeError, match=method):
        getattr(api.database, method)
    assert api.connection.mock_calls == []
    assert api.sender.events == []


@pytest.mark.parametrize("module,names", [
    ("azure.cosmos", ("UserProxy", "Permission", "PermissionMode")),
    ("azure.cosmos.aio", ("UserProxy",)),
    ("azure.cosmos.documents", ("PermissionMode",)),
    ("azure.cosmos.database", ("UserProxy",)),
    ("azure.cosmos.aio._database", ("UserProxy",)),
])
def test_user_permission_types_are_not_exported_rust(module, names):
    """User and permission types are not exported from public modules."""
    public_module = importlib.import_module(module)
    for name in names:
        assert not hasattr(public_module, name)
        assert name not in getattr(public_module, "__all__", ())


def test_user_permission_constants_are_removed_rust():
    """The User and Permission resource types and the resource token expiry header
    constant are removed.
    """
    from azure.cosmos.http_constants import HttpHeaders, ResourceType

    assert not hasattr(ResourceType, "User")
    assert not hasattr(ResourceType, "Permission")
    assert not hasattr(HttpHeaders, "ResourceTokenExpiry")


@pytest.mark.parametrize("module", [
    "azure.cosmos.user", "azure.cosmos.aio._user", "azure.cosmos.permission",
])
def test_user_permission_modules_are_removed_rust(module):
    """The user and permission modules can no longer be imported."""
    with pytest.raises(ModuleNotFoundError) as error:
        importlib.import_module(module)
    assert error.value.name == module


@pytest.mark.parametrize("module", [
    "azure.cosmos._cosmos_client_connection",
    "azure.cosmos.aio._cosmos_client_connection_async",
])
def test_old_connection_user_permission_operations_are_removed_rust(module):
    """The old connection class has no user or permission methods, but it still has
    DeleteDatabase.
    """
    connection = importlib.import_module(module).CosmosClientConnection
    for resource in ("User", "Permission"):
        for operation in ("Create", "Upsert", "Read", "Replace", "Delete"):
            assert not hasattr(connection, operation + resource)
        for operation in ("Read", "Query"):
            assert not hasattr(connection, operation + resource + "s")
    assert not hasattr(connection, "_GetDatabaseIdWithPathForUser")
    assert not hasattr(connection, "_GetUserIdWithPathForPermission")
    assert callable(connection.DeleteDatabase)


def test_permission_token_expiry_is_not_a_typed_setting_rust():
    """ResourceSettings has no resource_token_expiry_seconds field."""
    with pytest.raises(TypeError, match="resource_token_expiry_seconds"):
        ResourceSettings(resource_token_expiry_seconds=60)


@pytest.mark.parametrize("option", ["resource_token_expiry_seconds", "resourceTokenExpirySeconds"])
def test_permission_token_expiry_is_not_a_request_option_rust(option):
    """The resource token expiry option is rejected as an unknown request option, in
    both snake_case and camelCase.
    """
    with pytest.raises(TypeError, match="Unknown request option"):
        build_request_headers_and_settings({option: 60})


def test_hedging_strategy_object_can_hold_threshold_steps_rust():
    """A CrossRegionHedgingStrategy object can still be created with
    threshold_steps_ms. The current request path rejects it only when the strategy
    is used.
    """
    strategy = CrossRegionHedgingStrategy({"threshold_ms": 100, "threshold_steps_ms": 50})
    assert strategy.threshold_steps_ms == 50


@pytest.mark.parametrize("asynchronous", [False, True])
def test_client_rejects_threshold_steps_but_old_request_path_keeps_them_rust(asynchronous, monkeypatch):
    """A client on the current request path rejects threshold_steps_ms before anything
    is set up. A client on the old request path passes the strategy on unchanged.
    """
    module = "azure.cosmos.aio._cosmos_client" if asynchronous else "azure.cosmos.cosmos_client"
    connection = MagicMock()
    monkeypatch.setattr(module + ".CosmosClientConnection", connection)
    cls = AsyncCosmosClient if asynchronous else CosmosClient
    options = {"availability_strategy": {"threshold_ms": 100, "threshold_steps_ms": 50}}
    with pytest.raises(TypeError, match="threshold_steps_ms"):
        cls("https://example.invalid", "ZmFrZQ==", _backend="rust", **options)
    connection.assert_not_called()
    client = cls("https://example.invalid", "ZmFrZQ==", _backend="core-python", **options)
    assert client._adapter.name == "core-python"
    assert connection.call_args.kwargs["availability_strategy"] == options["availability_strategy"]


@pytest.fixture(params=[False, True], ids=["sync", "async"])
def client_constructor(request, monkeypatch):
    """The sync or async client class, with the old connection class replaced by a
    mock.
    """
    asynchronous = request.param
    module = "azure.cosmos.aio._cosmos_client" if asynchronous else "azure.cosmos.cosmos_client"
    connection = MagicMock()
    monkeypatch.setattr(module + ".CosmosClientConnection", connection)
    return SimpleNamespace(
        cls=AsyncCosmosClient if asynchronous else CosmosClient,
        module=module, connection=connection,
    )


def construct_client(cls, connection_string, **kwargs):
    """Create a client from an endpoint and key, or from a connection string."""
    if connection_string:
        return cls.from_connection_string(
            "AccountEndpoint=https://example.invalid;AccountKey=ZmFrZQ==", **kwargs,
        )
    return cls("https://example.invalid", "ZmFrZQ==", **kwargs)


@pytest.mark.parametrize("request_path", ["rust", "core-python"], ids=["current", "old"])
@pytest.mark.parametrize("credential_factory", [
    lambda: {"dbs/sales/colls/orders": "removed-token"},
    lambda: {"resourceTokens": {"dbs/sales": "removed-token"}},
    lambda: {"permissionFeed": [{"resource": "dbs/sales", "_token": "removed-token"}]},
    lambda: {"masterKey": "ZmFrZQ==", "resourceTokens": None},
    lambda: {"masterKey": "ZmFrZQ==", "permissionFeed": []},
    lambda: [{"resource": "dbs/sales", "_token": "removed-token"}],
    lambda: ({"resource": "dbs/sales", "_token": "removed-token"},),
    lambda: ({"resource": "dbs/sales", "_token": "removed-token"} for _ in range(1)),
    lambda: {},
    lambda: [],
])
def test_removed_credentials_fail_before_any_setup_rust(
    client_constructor, request_path, credential_factory, monkeypatch,
):
    """Resource-token credentials, including ones mixed with a master key, and empty
    credentials raise ValueError on both request paths before anything is set up.
    """
    factory_name = "make_async_backend" if client_constructor.cls is AsyncCosmosClient else "make_backend"
    factory = MagicMock()
    monkeypatch.setattr(client_constructor.module + "." + factory_name, factory)
    with pytest.raises(ValueError, match="Resource-token|resource-token"):
        client_constructor.cls(
            "https://example.invalid", credential_factory(), _backend=request_path,
        )
    factory.assert_not_called()
    client_constructor.connection.assert_not_called()


@pytest.mark.parametrize("module", [
    "azure.cosmos._cosmos_client_connection",
    "azure.cosmos.aio._cosmos_client_connection_async",
])
@pytest.mark.parametrize("field,value", [("resourceTokens", None), ("permissionFeed", [])])
def test_removed_auth_fields_cannot_be_used_by_direct_connections_rust(module, field, value):
    """The old connection class rejects resourceTokens and permissionFeed, even next to
    a master key, and its credential type no longer lists them.
    """
    connection_module = importlib.import_module(module)
    assert field not in connection_module.CredentialDict.__annotations__
    with pytest.raises(ValueError, match="resource-token"):
        connection_module.CosmosClientConnection(
            "https://example.invalid", {"masterKey": "ZmFrZQ==", field: value},
        )


def test_resource_token_header_selection_is_removed_rust():
    """Authorization headers are no longer built from resource tokens. Without a master
    key, no header is returned.
    """
    from azure.cosmos import auth

    assert not hasattr(auth, "__get_authorization_token_using_resource_token")
    connection = SimpleNamespace(master_key=None)
    assert auth._get_authorization_header(
        connection, "get", "dbs/sales", "dbs/sales", True, "dbs", {},
    ) is None


@pytest.mark.parametrize("request_path", ["rust", "core-python"], ids=["current", "old"])
@pytest.mark.parametrize("credential", ["ZmFrZQ==", {"masterKey": "ZmFrZQ=="}])
def test_account_key_forms_remain_supported_rust(client_constructor, request_path, credential, monkeypatch):
    """A key given as a string or as {"masterKey": ...} works on both request paths and
    ends up as the same key. Creating the client does not set up its connection yet.
    """
    open_connection = MagicMock(
        side_effect=AssertionError("Creating the client must not set up its connection"),
    )
    monkeypatch.setattr("azure.cosmos._rust.acquire_driver_handle", open_connection)
    client = client_constructor.cls("https://example.invalid", credential, _backend=request_path)
    try:
        assert client_constructor.connection.call_args.kwargs["auth"] == {"masterKey": "ZmFrZQ=="}
        assert client._adapter.name == request_path
        if request_path == "rust":
            assert client._adapter._master_key == "ZmFrZQ=="
            assert client._adapter._token_credential is None
            assert client._adapter._driver_handle is None
        open_connection.assert_not_called()
    finally:
        finish(client._adapter.close())


@pytest.mark.parametrize("request_path", ["rust", "core-python"], ids=["current", "old"])
@pytest.mark.parametrize("async_credential", [False, True])
def test_entra_credentials_match_client_type_without_fetching_a_token_rust(
    client_constructor, request_path, async_credential, monkeypatch,
):
    """A token credential is kept as given, without fetching a token or setting up the
    connection. On the current request path, the sync client rejects an async
    credential.
    """
    open_connection = MagicMock(
        side_effect=AssertionError("Creating the client must not set up its connection"),
    )
    monkeypatch.setattr("azure.cosmos._rust.acquire_driver_handle", open_connection)

    class Credential:
        def get_token(self, *scopes, **kwargs):
            raise AssertionError("Creating the client must not fetch a token")

    class AsyncCredential:
        async def get_token(self, *scopes, **kwargs):
            raise AssertionError("Creating the client must not fetch a token")

    credential = AsyncCredential() if async_credential else Credential()
    if request_path == "rust" and client_constructor.cls is CosmosClient and async_credential:
        with pytest.raises(TypeError, match="requires a synchronous token credential"):
            client_constructor.cls("https://example.invalid", credential, _backend=request_path)
        client_constructor.connection.assert_not_called()
        open_connection.assert_not_called()
        return
    client = client_constructor.cls("https://example.invalid", credential, _backend=request_path)
    try:
        assert client_constructor.connection.call_args.kwargs["auth"]["clientSecretCredential"] is credential
        if request_path == "rust":
            assert client._adapter._token_credential is credential
            assert client._adapter._master_key is None
            assert client._adapter._driver_handle is None
        open_connection.assert_not_called()
    finally:
        finish(client._adapter.close())


@pytest.mark.parametrize("connection_string", [False, True], ids=["direct", "connection-string"])
@pytest.mark.parametrize("options", EXCLUDED_OPTIONS + [
    {"threshold_steps_ms": None},
    {"preTriggerInclude": []},
    {"headers": {"x-ms-documentdb-post-trigger-include": "auditOrder"}},
])
def test_constructor_rejects_excluded_inputs_before_any_setup_rust(
    client_constructor, connection_string, options, monkeypatch,
):
    """Excluded options passed to the client constructor raise TypeError before
    anything is set up, both with an endpoint and key and with a connection string.
    """
    factory_name = "make_async_backend" if client_constructor.cls is AsyncCosmosClient else "make_backend"
    factory = MagicMock()
    monkeypatch.setattr(client_constructor.module + "." + factory_name, factory)
    with pytest.raises(TypeError, match="not supported"):
        construct_client(
            client_constructor.cls, connection_string, _backend="rust", **options,
        )
    factory.assert_not_called()
    client_constructor.connection.assert_not_called()


@pytest.mark.parametrize("connection_string", [False, True], ids=["direct", "connection-string"])
@pytest.mark.parametrize("request_path", ["rust", "core-python"], ids=["current", "old"])
def test_supported_constructor_keeps_request_path_and_threshold_rust(
    client_constructor, connection_string, request_path,
):
    """A supported availability_strategy keeps the chosen request path. On the current
    request path, its threshold_ms becomes the client's default hedging threshold.
    """
    strategy = {"threshold_ms": 100}
    client = construct_client(
        client_constructor.cls, connection_string, _backend=request_path,
        availability_strategy=strategy,
    )
    assert client._adapter.name == request_path
    assert client._client_context.defaults.hedging_threshold_ms == (
        100 if request_path == "rust" else None
    )
    assert client_constructor.connection.call_args.kwargs["availability_strategy"] == strategy
    client_constructor.connection.assert_called_once()


@pytest.mark.parametrize("connection_string", [False, True], ids=["direct", "connection-string"])
@pytest.mark.parametrize("options", EXCLUDED_OPTIONS)
def test_old_request_path_constructor_keeps_excluded_options_rust(
    client_constructor, connection_string, options,
):
    """A client on the old request path accepts the excluded options and passes them on
    unchanged.
    """
    client = construct_client(
        client_constructor.cls, connection_string, _backend="core-python", **options,
    )
    assert client._adapter.name == "core-python"
    for name, value in options.items():
        assert client_constructor.connection.call_args.kwargs[name] == value


@pytest.mark.parametrize("connection_string", [False, True], ids=["direct", "connection-string"])
def test_constructor_exclusions_follow_environment_and_explicit_override_rust(
    client_constructor, connection_string, monkeypatch,
):
    """When the COSMOS_BACKEND environment variable selects the current request path,
    excluded options are rejected. Choosing the old request path explicitly still
    accepts them.
    """
    monkeypatch.setenv("COSMOS_BACKEND", "rust")
    with pytest.raises(TypeError, match="pre_trigger_include"):
        construct_client(client_constructor.cls, connection_string, pre_trigger_include=None)
    client_constructor.connection.assert_not_called()
    client = construct_client(
        client_constructor.cls, connection_string,
        _backend="core-python", pre_trigger_include=None,
    )
    assert client._adapter.name == "core-python"
