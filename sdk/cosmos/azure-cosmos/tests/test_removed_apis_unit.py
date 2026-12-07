# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Unit tests for the public APIs this version of the SDK removed.

The removed APIs are users and permissions, stored procedures, triggers and
user-defined functions, conflicts, read_offer, is_system_key,
get_database_account, the proxy and SSL settings, the read timeout settings
on ConnectionPolicy, and the client options that control parallel requests to
other regions. Looking up a removed member raises AttributeError that
says why it is gone and what to use instead. No test contacts a Cosmos DB account.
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
from azure.cosmos.aio._container import ContainerProxy as AsyncContainerProxy
from azure.cosmos.aio._database import DatabaseProxy as AsyncDatabaseProxy
from azure.cosmos.container import ContainerProxy
from azure.cosmos.documents import ConnectionPolicy
from azure.cosmos.database import DatabaseProxy
from azure.cosmos.http_constants import HttpHeaders, ResourceType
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


def test_samples_do_not_use_removed_apis():
    """The samples do not use removed APIs, or the modules, options and headers
    that belonged to them.
    """
    samples = sorted((Path(__file__).resolve().parents[1] / "samples").rglob("*.py"))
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
        "read_offer", "get_database_account", "DatabaseAccount",
    }
    removed_modules = {
        "azure.cosmos.scripts", "azure.cosmos.aio._scripts",
        "azure.cosmos.user", "azure.cosmos.aio._user", "azure.cosmos.permission",
    }
    options = {
        "pre_trigger_include", "post_trigger_include", "preTriggerInclude", "postTriggerInclude",
        "resource_token_expiry_seconds", "resourceTokenExpirySeconds",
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
