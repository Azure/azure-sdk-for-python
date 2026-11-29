# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Checks the User-Agent options on the current and old request paths.

user_agent, user_agent_overwrite and user_agent_use_env are rejected on the current
request path, and the error points to user_agent_suffix instead. The old request
path still accepts them.
"""

import asyncio
import inspect
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from azure.cosmos._backend.capabilities import prepare_operation_kwargs, reject_rust_arguments
from common.test_connection_policy_unit import client_module, construct_client  # pylint: disable=unused-import
from common.test_network_span_namer_unit import current_client  # pylint: disable=unused-import


UNSUPPORTED_SETTINGS = [
    ("user_agent", "alpha-orders"),
    ("user_agent", ""),
    ("user_agent", None),
    ("user_agent_overwrite", True),
    ("user_agent_overwrite", False),
    ("user_agent_overwrite", None),
    ("user_agent_use_env", True),
    ("user_agent_use_env", False),
    ("user_agent_use_env", None),
]


@pytest.mark.parametrize("name,value", UNSUPPORTED_SETTINGS)
@pytest.mark.parametrize("from_connection_string", [False, True])
@pytest.mark.parametrize("selection", ["keyword", "environment"])
def test_constructor_rejects_user_agent_controls_before_any_setup(
    client_module, monkeypatch, name, value, from_connection_string, selection
):
    """The client constructor rejects each User-Agent option before any setup.

    Any value counts, including None. The current request path can be chosen by
    keyword or by the COSMOS_BACKEND environment variable. The error mentions
    user_agent_suffix, and the caller's value is not changed.
    """
    adapter_factory = Mock(side_effect=AssertionError("Adapter must not be created"))
    connection = Mock(side_effect=AssertionError("Old request path connection must not be created"))
    asynchronous = ".aio." in client_module.__name__
    monkeypatch.setattr(client_module, "make_async_backend" if asynchronous else "make_backend", adapter_factory)
    monkeypatch.setattr(client_module, "CosmosClientConnection", connection)
    monkeypatch.delenv("COSMOS_BACKEND", raising=False)
    kwargs = {name: value}
    if selection == "keyword":
        monkeypatch.setenv("COSMOS_BACKEND", "core-python")
        kwargs["_backend"] = "rust"
    elif selection == "environment":
        monkeypatch.setenv("COSMOS_BACKEND", "rust")

    with pytest.raises(TypeError, match=f"{name} is not supported by Rust-backed APIs") as error:
        if from_connection_string:
            client_module.CosmosClient.from_connection_string(
                "AccountEndpoint=https://user-agent.invalid;AccountKey=ZmFrZQ==;", **kwargs
            )
        else:
            client_module.CosmosClient("https://user-agent.invalid", "ZmFrZQ==", **kwargs)
    assert "user_agent_suffix" in str(error.value)
    adapter_factory.assert_not_called()
    connection.assert_not_called()
    assert kwargs[name] is value


@pytest.mark.parametrize("name,value", UNSUPPORTED_SETTINGS)
@pytest.mark.parametrize("location", ["keyword", "request_options", "feed_options"])
def test_user_agent_rejection_depends_on_presence_and_keeps_old_path_options(name, value, location):
    """The option is rejected if it is present at all, wherever it is passed.

    On the old request path the same options are left unchanged.
    """
    options = {name: value}
    kwargs = options if location == "keyword" else {location: options}
    with pytest.raises(TypeError, match=f"{name} is not supported by Rust-backed APIs"):
        reject_rust_arguments(kwargs)

    old_path_proxy = SimpleNamespace(_client_context=SimpleNamespace(adapter=SimpleNamespace(name="core-python")))
    prepare_operation_kwargs(old_path_proxy, kwargs)
    assert options == {name: value}
    if location != "keyword":
        assert kwargs[location] is options


@pytest.mark.parametrize("name", ["user_agent", "user_agent_overwrite", "user_agent_use_env"])
@pytest.mark.parametrize("operation,args", [("read_item", ("order-42",)), ("read_all_items", ())])
def test_public_operations_reject_user_agent_before_work(current_client, name, operation, args):
    """read_item and read_all_items reject the User-Agent options before any work.

    No client handle is requested and no request is sent.
    """
    kwargs = {name: None}
    if operation == "read_item":
        kwargs["partition_key"] = "customer-17"
    with pytest.raises(TypeError, match=f"{name} is not supported by Rust-backed APIs"):
        result = getattr(current_client.container, operation)(*args, **kwargs)
        if inspect.isawaitable(result):
            asyncio.run(result)
    current_client.get_handle.assert_not_called()
    current_client.execute.assert_not_called()
    current_client.execute_pages.assert_not_called()


@pytest.mark.parametrize("name,value", UNSUPPORTED_SETTINGS)
@pytest.mark.parametrize("from_connection_string", [False, True])
@pytest.mark.parametrize("selected_path", ["core-python", None])
def test_old_path_constructor_keeps_user_agent_controls(
    construct_client, client_module, monkeypatch, name, value, from_connection_string, selected_path
):
    """On the old request path, the constructor passes the User-Agent options through.
    """
    monkeypatch.setenv("COSMOS_BACKEND", "core-python")
    construct_client(
        _backend=selected_path,
        from_connection_string=from_connection_string,
        **{name: value},
    )
    assert client_module.CosmosClientConnection.call_args.kwargs[name] is value


@pytest.mark.parametrize("suffix", [None, "", "alpha-orders"])
@pytest.mark.parametrize("from_connection_string", [False, True])
def test_current_path_constructor_keeps_supported_suffix(construct_client, monkeypatch, suffix, from_connection_string):
    """On the current request path, user_agent_suffix is kept in the client settings.

    An empty or missing suffix leaves no client settings at all.
    """
    monkeypatch.setenv("AZURE_HTTP_USER_AGENT", "alpha-platform")
    client, _ = construct_client(user_agent_suffix=suffix, from_connection_string=from_connection_string)
    config = client._adapter._client_config
    if suffix:
        assert config.user_agent_suffix == suffix
    else:
        assert config is None
    reject_rust_arguments({})
