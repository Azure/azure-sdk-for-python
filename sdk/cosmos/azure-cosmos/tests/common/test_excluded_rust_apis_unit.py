# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Tests for APIs and options that were removed or are not supported.

Removed APIs, such as scripts, users, permissions, raw request and response hooks,
and resource-token credentials, are absent or rejected.
Trigger options and threshold_steps_ms are rejected before anything is sent.
"""
import ast
import asyncio
import importlib
import inspect
import typing
from copy import deepcopy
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
from azure.cosmos._backend.client_config import build_client_config
from azure.cosmos._backend.request_settings import ItemSettings, ResourceSettings
from azure.cosmos._availability_strategy_config import CrossRegionHedgingStrategy
from azure.cosmos._helpers._client_context import CosmosClientContext
from azure.cosmos._helpers._request_settings import build_request_headers_and_settings
from azure.cosmos.partition_key import NonePartitionKeyValue, NullPartitionKeyValue, _Undefined
from common.test_connection_free_items_unit import FakeSender, AsyncFakeSender

_AVAILABILITY_ERROR = r"^availability_strategy is supported only on read_item, read_items, and query_items\.$"


@pytest.mark.parametrize("proxy", [ContainerProxy, AsyncContainerProxy])
@pytest.mark.parametrize("method", ["list_conflicts", "query_conflicts", "get_conflict", "delete_conflict"])
def test_retired_conflict_methods_absent_rust(proxy, method):
    assert not hasattr(proxy, method)


def finish(result):
    """Run the result to completion if it can be awaited, otherwise return it."""
    return asyncio.run(result) if inspect.isawaitable(result) else result


@pytest.fixture(name="api", params=[False, True], ids=["sync", "async"])
def api_case(request):
    """Container and database objects for a sync or async client. Requests go to a fake
    sender. The connection is a mock, so any request that skips the sender shows up
    in its calls.
    """
    asynchronous = request.param
    sender = AsyncFakeSender() if asynchronous else FakeSender()
    connection = MagicMock()
    connection._adapter = sender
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
]

@pytest.mark.parametrize("method,arguments", ITEM_CALLS)
@pytest.mark.parametrize("option", ["raw_request_hook", "raw_response_hook"])
@pytest.mark.parametrize("nested", [None, "request_options", "feed_options", "options"])
@pytest.mark.parametrize("value", [None, False, lambda _message: None])
def test_removed_raw_hooks_never_send_rust(
    api, method, arguments, option, nested, value,
):
    """raw_request_hook and raw_response_hook are rejected on item calls, both as
    keyword arguments and inside option dictionaries. Nothing is sent, and the
    caller's dictionary is not changed.
    """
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
    {"initial_headers": {"X-MS-DOCUMENTDB-PRE-TRIGGER-EXCLUDE": "validateOrder"}},
    {"feed_options": {"initialHeaders": {"x-ms-documentdb-post-trigger-exclude": "auditOrder"}}},
    {"availability_strategy": {"threshold_ms": 100, "threshold_steps_ms": 50}},
    {"request_options": {"availabilityStrategy": {"threshold_steps_ms": None}}},
]


RESOURCE_CALLS = [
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
]


@pytest.fixture
def resource_api(api):
    client = object.__new__(AsyncCosmosClient if api.asynchronous else CosmosClient)
    client._response_state = api.connection
    client._adapter = api.sender
    client._client_context = api.database._client_context
    return {"client": client, "database": api.database, "container": api.container}


@pytest.mark.parametrize("option", ["raw_request_hook", "raw_response_hook"])
@pytest.mark.parametrize("nested", [None, "request_options", "feed_options", "options"])
@pytest.mark.parametrize("target,method,arguments", RESOURCE_CALLS)
def test_removed_raw_hooks_reject_resource_and_compound_calls_rust(
    api, resource_api, option, nested, target, method, arguments,
):
    """The raw hooks are also rejected on container, database and client calls,
    before anything is sent.
    """
    proxy = resource_api[target]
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
    rejected before sending, and the connection is not used.
    """
    unsupported_strategy = (
        method not in ("read_item", "query_items")
        and ("availability_strategy" in options or "availabilityStrategy" in options.get("request_options", {}))
    )
    with pytest.raises(TypeError, match=_AVAILABILITY_ERROR if unsupported_strategy else "not supported"):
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


@pytest.mark.parametrize("header", ["If-Match", "IF-NONE-MATCH"])
def test_client_headers_cannot_set_a_condition_rust(header):
    """A condition compares one resource's ETag, so it cannot be a client-wide header.
    Otherwise it would reach calls that do not support it, or be sent next to a
    different condition given on the call.
    """
    with pytest.raises(TypeError, match="cannot be a client-wide header"):
        build_client_config(headers={header: '"v1"'})


@pytest.mark.parametrize("header,hint", [
    ("x-ms-documentdb-query-enable-scan", "matching option on each call"),
    ("X-MS-MAX-ITEM-COUNT", "matching option on each call"),
    ("x-ms-cosmos-priority-level", "client's priority keyword"),
    ("x-ms-cosmos-throughput-bucket", "client's throughput_bucket keyword"),
])
def test_client_headers_cannot_set_a_call_setting_rust(header, hint):
    """A setting that each call checks, and can override, cannot be a client-wide header.

    A client-wide header would be added after those checks, so it could override a
    value the call chose, or send a value the call would reject.
    """
    with pytest.raises(TypeError, match=f"cannot be a client-wide header; .*{hint}"):
        build_client_config(headers={header: "1"})
    build_client_config(headers={"X-Custom": "1"})


@pytest.mark.parametrize("name", ["scripts", "is_system_key"])
def test_removed_container_properties_are_absent_rust(api, name):
    """Containers have no scripts or is_system_key property, and looking them up
    sends nothing.
    """
    assert not hasattr(type(api.container), name)
    assert not hasattr(api.container, "_scripts")
    with pytest.raises(AttributeError, match=name):
        getattr(api.container, name)
    assert api.sender.events == []
    assert api.connection.mock_calls == []


_USERS = "Cosmos DB users and permissions are not supported in vNext."
_OFFER = "It was removed in vNext. Use get_throughput() instead."
_CONFLICTS = "Conflict APIs are not available in this vNext preview. They are planned for general availability."
REMOVED_MEMBERS = [
    ("client", "get_database_account",
     "Account settings are not part of the vNext client. Read them through the Azure management API, "
     "for example with the azure-mgmt-cosmosdb package."),
    ("database", "read_offer", _OFFER),
    *[("database", name, _USERS) for name in (
        "get_user_client", "list_users", "query_users", "create_user", "upsert_user", "replace_user", "delete_user",
    )],
    ("container", "scripts", "Stored procedures, triggers, and user-defined functions are not supported in vNext."),
    ("container", "is_system_key",
     "Containers with a system-defined partition key are not supported in vNext. To check a container, "
     'use container.read()["partitionKey"].get("systemKey", False).'),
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
def test_removed_member_error_says_why_rust(api, kind, name, reason):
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
    assert api.sender.events == []
    assert api.connection.mock_calls == []


@pytest.mark.parametrize("kind", ["client", "database", "container"])
def test_misspelled_member_keeps_the_usual_error_rust(api, kind):
    """A misspelled name gets Python's usual message with nothing added, and keeps
    the name so Python can suggest the right one.
    """
    target = _target(api, kind)
    with pytest.raises(AttributeError) as error:
        getattr(target, "reed_item")

    assert str(error.value) == f"'{type(target).__name__}' object has no attribute 'reed_item'"
    assert error.value.name == "reed_item"
    assert error.value.obj is target


@pytest.mark.parametrize("method", [name for name, _ in ITEM_CALLS] + ["read_items"])
def test_public_item_signatures_do_not_advertise_triggers_rust(api, method):
    """Item methods do not list pre_trigger_include or post_trigger_include as
    parameters.
    """
    parameters = inspect.signature(getattr(type(api.container), method)).parameters
    assert "pre_trigger_include" not in parameters
    assert "post_trigger_include" not in parameters


@pytest.mark.parametrize("proxy", [ContainerProxy, AsyncContainerProxy])
@pytest.mark.parametrize("method,hidden", [
    *[(name, ("retry_write", "availability_strategy")) for name in (
        "create_item", "upsert_item", "replace_item", "patch_item", "delete_item", "execute_item_batch",
    )],
    ("read_all_items", ("availability_strategy",)),
    ("query_items_change_feed", ("availability_strategy",)),
])
def test_signatures_do_not_advertise_unsupported_options_rust(proxy, method, hidden):
    """Write methods do not list retry_write or availability_strategy, and
    read_all_items and query_items_change_feed (including its overloads) do not
    list availability_strategy, because these options cannot be used there.
    """
    function = inspect.unwrap(getattr(proxy, method))
    for signature in [inspect.signature(function)] + [
        inspect.signature(overload)
        for overload in getattr(typing, "get_overloads", lambda _function: [])(function)
    ]:
        for name in hidden:
            assert name not in signature.parameters


@pytest.mark.parametrize("method,option", [
    ("execute_item_batch", "response_hook"),
    ("query_items", "enable_cross_partition_query"),
])
def test_async_signatures_declare_supported_keywords_rust(method, option):
    function = inspect.unwrap(getattr(AsyncContainerProxy, method))
    for candidate in (function, *getattr(typing, "get_overloads", lambda _: [])(function)):
        parameter = inspect.signature(candidate).parameters[option]
        assert parameter.kind == inspect.Parameter.KEYWORD_ONLY
        assert parameter.default is None


OPERATION_CALLS = [
    *(("container", method, arguments) for method, arguments in ITEM_CALLS),
    ("container", "delete_all_items_by_partition_key", {"partition_key": "customer-17"}),
    ("container", "query_items_change_feed", {}),
    *RESOURCE_CALLS,
]


@pytest.mark.parametrize("method,arguments,supports_strategy", [
    ("upsert_item", {"body": {"id": "order-42"}}, False),
    ("execute_item_batch", {"batch_operations": [("read", ("id",))], "partition_key": "pk"}, False),
    ("get_throughput", {}, False),
    ("read_item", {"item": "order-42", "partition_key": "customer-17"}, True),
])
@pytest.mark.parametrize("options,name", [
    ({"consistency_level": None}, "consistency_level"),
    ({"initial_headers": {"x-ms-consistency-level": "Session"}}, "x-ms-consistency-level"),
    ({"feed_options": {"initialHeaders": {"X-MS-CONSISTENCY-LEVEL": "Session"}}}, "X-MS-CONSISTENCY-LEVEL"),
    ({"request_options": {"consistencyLevel": "Session"}}, "consistencyLevel"),
    ({"request_options": {}, "feed_options": {"consistencyLevel": "Session"}}, "consistencyLevel"),
])
def test_removed_consistency_option_gives_applicable_advice_rust(
    api, method, arguments, supports_strategy, options, name
):
    with pytest.raises(TypeError) as error:
        finish(getattr(api.container, method)(**arguments, **options))
    message = str(error.value)
    assert name in message
    if supports_strategy:
        assert "use read_consistency_strategy" in message
    else:
        assert "no per-call replacement" in message
        assert "read_consistency_strategy" not in message
    assert not api.sender.events
    assert not api.connection.mock_calls


@pytest.mark.parametrize("method,arguments", [
    call for call in ITEM_CALLS if call[0] in ("upsert_item", "replace_item")
])
def test_async_response_hook_rejected_before_item_write_rust(api, method, arguments):
    async def hook(_headers, _item):
        pytest.fail("The hook must not run")

    with pytest.raises(TypeError, match=f"{method} response_hook must be synchronous"):
        finish(getattr(api.container, method)(**arguments, response_hook=hook))
    assert not api.sender.events
    assert not api.connection.mock_calls


@pytest.mark.parametrize("method,arguments", [
    call for call in ITEM_CALLS if call[0] in ("upsert_item", "replace_item", "delete_item")
])
@pytest.mark.parametrize("options", [
    {"populate_query_metrics": None}, {"populate_query_metrics": False}, {"populate_query_metrics": True},
    {"request_options": {"populateQueryMetrics": None}},
    {"request_options": {}, "feed_options": {"populate_query_metrics": True}},
])
def test_item_write_rejects_query_metrics_rust(api, method, arguments, options):
    with pytest.raises(TypeError, match="populate_query_metrics|populateQueryMetrics"):
        finish(getattr(api.container, method)(**arguments, **options))
    assert not api.sender.events
    assert not api.connection.mock_calls


@pytest.mark.parametrize("target,method,arguments", [
    call for call in OPERATION_CALLS
    if call[1] in ("delete_item", "execute_item_batch", "get_throughput", "replace_throughput", "delete_database")
])
@pytest.mark.parametrize("options", [
    {"no_response": True}, {"no_response": False}, {"no_response": None},
    {"request_options": {"responsePayloadOnWriteDisabled": False}},
    {"request_options": {}, "feed_options": {"responsePayloadOnWriteDisabled": True}},
    {"feed_options": {"no_response": None}},
])
def test_unsupported_no_response_never_dispatches_rust(api, resource_api, target, method, arguments, options):
    with pytest.raises(TypeError, match=f"{method}.*no_response"):
        finish(getattr(resource_api[target], method)(**arguments, **options))
    assert not api.sender.events
    assert not api.connection.mock_calls


@pytest.mark.parametrize("target,method,arguments", [
    call for call in OPERATION_CALLS if call[1] in ("replace_throughput", "delete_database")
])
@pytest.mark.parametrize("options", [
    {"max_item_count": None}, {"max_item_count": 5},
    {"request_options": {}, "feed_options": {"maxItemCount": 5}},
])
def test_write_rejects_max_item_count_rust(api, resource_api, target, method, arguments, options):
    with pytest.raises(TypeError, match=f"{method}.*'max_item_count'"):
        finish(getattr(resource_api[target], method)(**arguments, **options))
    assert not api.sender.events
    assert not api.connection.mock_calls


@pytest.mark.parametrize("target,method,arguments", [
    call for call in OPERATION_CALLS if call[1] in ("get_throughput", "replace_throughput")
])
@pytest.mark.parametrize("options", [
    {"populate_query_metrics": None},
    {"request_options": {"populateQueryMetrics": None}},
    {"request_options": {}, "feed_options": {"populateQueryMetrics": True}},
])
def test_throughput_rejects_query_metrics_rust(api, resource_api, target, method, arguments, options):
    with pytest.raises(TypeError, match="'populate_query_metrics'"):
        finish(getattr(resource_api[target], method)(**arguments, **options))
    assert not api.sender.events
    assert not api.connection.mock_calls


@pytest.mark.parametrize("method,arguments", [
    call for call in ITEM_CALLS if call[0] not in ("query_items", "read_all_items")
])
@pytest.mark.parametrize("options", [
    {"connection_timeout": None},
    {"request_options": {"connection_timeout": None}},
    {"request_options": {}, "feed_options": {"connection_timeout": None}},
])
def test_item_connection_timeout_rejected_before_dispatch_rust(api, method, arguments, options):
    message = rf"^{method}\(\) does not support per-call option\(s\): 'connection_timeout'\. Set ConnectionPoolOptions"
    with pytest.raises(TypeError, match=message):
        finish(getattr(api.container, method)(**arguments, **options))
    assert not api.sender.events
    assert not api.connection.mock_calls


@pytest.mark.parametrize("target,method,arguments", [
    call for call in OPERATION_CALLS if call[1] not in ("read_item", "read_items", "query_items")
])
@pytest.mark.parametrize("options", [
    pytest.param({"availability_strategy": None}, id="keyword-none"),
    pytest.param({"availabilityStrategy": False}, id="camel-keyword-false"),
    pytest.param({"availability_strategy": True}, id="keyword-enabled"),
    pytest.param({"request_options": {"availabilityStrategy": {}}, "feed_options": {}}, id="request"),
    pytest.param({"request_options": {}, "feed_options": {"availability_strategy": False}}, id="shadowed-feed"),
    pytest.param({"options": {"availabilityStrategy": None}}, id="legacy-options"),
    pytest.param({"request_options": {"availability_strategy": None},
                  "feed_options": {"availabilityStrategy": {"threshold_ms": 25}}}, id="both"),
])
def test_explicit_availability_strategy_never_dispatches_rust(api, resource_api, target, method, arguments, options):
    original = deepcopy(options)
    with pytest.raises(TypeError, match=_AVAILABILITY_ERROR):
        finish(getattr(resource_api[target], method)(**arguments, **options))
    assert options == original
    assert not api.sender.events
    assert not api.connection.mock_calls


@pytest.mark.parametrize("target,method,arguments", OPERATION_CALLS)
@pytest.mark.parametrize("options", [
    pytest.param({"retry_write": None}, id="keyword"),
    pytest.param({"request_options": {"retry_write": False}, "feed_options": {}}, id="request"),
    pytest.param({"request_options": {}, "feed_options": {"retry_write": None}}, id="shadowed-feed"),
])
def test_explicit_retry_write_never_dispatches_rust(api, resource_api, target, method, arguments, options):
    original = deepcopy(options)
    with pytest.raises(TypeError, match=r"^retry_write is not supported by this SDK; omit this keyword\."):
        finish(getattr(resource_api[target], method)(**arguments, **options))
    assert options == original
    assert not api.sender.events
    assert not api.connection.mock_calls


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
        "scripts", "is_system_key", "ScriptsProxy", "TriggerType", "TriggerOperation",
        "list_conflicts", "query_conflicts", "get_conflict", "delete_conflict",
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
    "azure.cosmos._change_feed.change_feed_fetcher",
    "azure.cosmos._change_feed.change_feed_iterable",
    "azure.cosmos._change_feed.change_feed_state",
    "azure.cosmos._change_feed.change_feed_start_from",
    "azure.cosmos._change_feed.aio.change_feed_fetcher",
    "azure.cosmos._change_feed.aio.change_feed_iterable",
])
def test_old_change_feed_modules_are_removed_rust(module):
    """The old change feed modules can no longer be imported."""
    with pytest.raises(ModuleNotFoundError) as error:
        importlib.import_module(module)
    # A clean install has no aio package; a source tree can retain its cache directory.
    missing = error.value.name
    assert missing == module or (missing == "azure.cosmos._change_feed.aio" and module.startswith(missing + "."))


@pytest.mark.parametrize("method", [
    "get_user_client", "list_users", "query_users", "create_user",
    "upsert_user", "replace_user", "delete_user", "_get_user_link",
])
def test_user_management_is_removed_rust(api, method):
    """Databases have no user methods, and looking them up sends nothing.
    """
    with pytest.raises(AttributeError, match=method):
        getattr(api.database, method)
    assert api.connection.mock_calls == []
    assert api.sender.events == []


@pytest.mark.parametrize("module,names", [
    ("azure.cosmos", ("UserProxy", "Permission", "PermissionMode", "DatabaseAccount")),
    ("azure.cosmos.aio", ("UserProxy",)),
    ("azure.cosmos.documents", ("PermissionMode", "DatabaseAccount")),
    ("azure.cosmos.database", ("UserProxy",)),
    ("azure.cosmos.aio._database", ("UserProxy",)),
])
def test_removed_types_are_not_exported_rust(module, names):
    """Removed types are not exported from public modules."""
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
    threshold_steps_ms. The client rejects it only when the strategy is used.
    """
    strategy = CrossRegionHedgingStrategy({"threshold_ms": 100, "threshold_steps_ms": 50})
    assert strategy.threshold_steps_ms == 50


@pytest.mark.parametrize("asynchronous", [False, True])
def test_client_rejects_threshold_steps_rust(asynchronous, monkeypatch):
    """A client rejects threshold_steps_ms before anything is set up.
    """
    module = "azure.cosmos.aio._cosmos_client" if asynchronous else "azure.cosmos.cosmos_client"
    setup = MagicMock()
    monkeypatch.setattr(module + ".CosmosClientContext", setup)
    cls = AsyncCosmosClient if asynchronous else CosmosClient
    options = {"availability_strategy": {"threshold_ms": 100, "threshold_steps_ms": 50}}
    with pytest.raises(TypeError, match="threshold_steps_ms"):
        cls("https://example.invalid", "ZmFrZQ==", **options)
    setup.assert_not_called()


@pytest.fixture(params=[False, True], ids=["sync", "async"])
def client_constructor(request, monkeypatch):
    """Track whether the sync or async constructor creates its client context."""
    asynchronous = request.param
    module = "azure.cosmos.aio._cosmos_client" if asynchronous else "azure.cosmos.cosmos_client"
    setup = MagicMock(wraps=CosmosClientContext)
    monkeypatch.setattr(module + ".CosmosClientContext", setup)
    return SimpleNamespace(
        cls=AsyncCosmosClient if asynchronous else CosmosClient,
        module=module, setup=setup,
    )


def construct_client(cls, connection_string, **kwargs):
    """Create a client from an endpoint and key, or from a connection string."""
    if connection_string:
        return cls.from_connection_string(
            "AccountEndpoint=https://example.invalid;AccountKey=ZmFrZQ==", **kwargs,
        )
    return cls("https://example.invalid", "ZmFrZQ==", **kwargs)


@pytest.mark.parametrize("connection_string", [False, True])
@pytest.mark.parametrize("expiry", [None, 60])
def test_constructor_rejects_resource_token_expiry_rust(client_constructor, connection_string, expiry):
    with pytest.raises(TypeError, match="resource_token_expiry_seconds"):
        construct_client(client_constructor.cls, connection_string, resource_token_expiry_seconds=expiry)
    client_constructor.setup.assert_not_called()


@pytest.mark.parametrize("credential_factory,error", [
    (lambda: {"dbs/sales/colls/orders": "removed-token"}, ValueError),
    (lambda: {"resourceTokens": {"dbs/sales": "removed-token"}}, ValueError),
    (lambda: {"permissionFeed": [{"resource": "dbs/sales", "_token": "removed-token"}]}, ValueError),
    (lambda: {"masterKey": "ZmFrZQ==", "resourceTokens": None}, ValueError),
    (lambda: {"masterKey": "ZmFrZQ==", "permissionFeed": []}, ValueError),
    (lambda: [{"resource": "dbs/sales", "_token": "removed-token"}], ValueError),
    (lambda: ({"resource": "dbs/sales", "_token": "removed-token"},), ValueError),
    (lambda: ({"resource": "dbs/sales", "_token": "removed-token"} for _ in range(1)), TypeError),
    (lambda: {}, ValueError),
    (lambda: [], ValueError),
])
def test_removed_credentials_fail_before_any_setup_rust(
    client_constructor, credential_factory, error, monkeypatch,
):
    """Resource-token credentials, including ones mixed with a master key, and empty
    credentials raise ValueError before anything is set up. A generator is not a
    supported credential type, so it raises TypeError.
    """
    factory_name = "make_async_adapter" if client_constructor.cls is AsyncCosmosClient else "make_adapter"
    factory = MagicMock()
    monkeypatch.setattr(client_constructor.module + "." + factory_name, factory)
    with pytest.raises(error, match="Resource-token|resource-token"):
        client_constructor.cls(
            "https://example.invalid", credential_factory(),
        )
    factory.assert_not_called()
    client_constructor.setup.assert_not_called()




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


@pytest.mark.parametrize("credential", ["ZmFrZQ==", {"masterKey": "ZmFrZQ=="}])
def test_account_key_forms_remain_supported_rust(client_constructor, credential, monkeypatch):
    """A key given as a string or as {"masterKey": ...} works and
    ends up as the same key. Creating the client does not set up its connection yet.
    """
    open_connection = MagicMock(
        side_effect=AssertionError("Creating the client must not set up its connection"),
    )
    monkeypatch.setattr("azure.cosmos._rust.acquire_driver_handle", open_connection)
    client = client_constructor.cls("https://example.invalid", credential)
    try:
        assert client._adapter.name == "rust"
        assert client._adapter._master_key == "ZmFrZQ=="
        assert client._adapter._token_credential is None
        assert client._adapter._driver_handle is None
        open_connection.assert_not_called()
    finally:
        finish(client._adapter.close())


@pytest.mark.parametrize("async_credential", [False, True])
def test_entra_credentials_match_client_type_without_fetching_a_token_rust(
    client_constructor, async_credential, monkeypatch,
):
    """A token credential is kept as given, without fetching a token or setting up the
    connection. The sync client rejects an async credential.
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
    if client_constructor.cls is CosmosClient and async_credential:
        with pytest.raises(TypeError, match="requires a synchronous token credential"):
            client_constructor.cls("https://example.invalid", credential)
        client_constructor.setup.assert_not_called()
        open_connection.assert_not_called()
        return
    client = client_constructor.cls("https://example.invalid", credential)
    try:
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
    factory_name = "make_async_adapter" if client_constructor.cls is AsyncCosmosClient else "make_adapter"
    factory = MagicMock()
    monkeypatch.setattr(client_constructor.module + "." + factory_name, factory)
    with pytest.raises(TypeError, match="not supported"):
        construct_client(
            client_constructor.cls, connection_string, **options,
        )
    factory.assert_not_called()
    client_constructor.setup.assert_not_called()


@pytest.mark.parametrize("connection_string", [False, True], ids=["direct", "connection-string"])
def test_supported_constructor_keeps_threshold_rust(
    client_constructor, connection_string,
):
    """A supported availability_strategy sets the client's default hedging threshold.
    """
    strategy = {"threshold_ms": 100}
    client = construct_client(
        client_constructor.cls, connection_string,
        availability_strategy=strategy,
    )
    assert client._adapter.name == "rust"
    assert client._client_context.defaults.hedging_threshold_ms == 100
    client_constructor.setup.assert_called_once()
