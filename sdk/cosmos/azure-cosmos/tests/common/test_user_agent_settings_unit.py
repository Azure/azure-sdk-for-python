# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Checks the User-Agent options.

user_agent, user_agent_overwrite and user_agent_use_env are rejected, and the error
points to user_agent_suffix instead.
"""

import asyncio
import inspect
from unittest.mock import Mock

import pytest

from azure.cosmos._backend.capabilities import reject_unsupported_arguments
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
def test_constructor_rejects_user_agent_controls_before_any_setup(
    client_module, monkeypatch, name, value, from_connection_string
):
    """The client constructor rejects each User-Agent option before any setup.

    Any value counts, including None. The error mentions
    user_agent_suffix, and the caller's value is not changed.
    """
    adapter_factory = Mock(side_effect=AssertionError("Adapter must not be created"))
    asynchronous = ".aio." in client_module.__name__
    monkeypatch.setattr(client_module, "make_async_adapter" if asynchronous else "make_adapter", adapter_factory)
    kwargs = {name: value}

    with pytest.raises(TypeError, match=f"{name} is not supported by this SDK") as error:
        if from_connection_string:
            client_module.CosmosClient.from_connection_string(
                "AccountEndpoint=https://user-agent.invalid;AccountKey=ZmFrZQ==;", **kwargs
            )
        else:
            client_module.CosmosClient("https://user-agent.invalid", "ZmFrZQ==", **kwargs)
    assert "user_agent_suffix" in str(error.value)
    adapter_factory.assert_not_called()
    assert kwargs[name] is value


@pytest.mark.parametrize("name,value", UNSUPPORTED_SETTINGS)
@pytest.mark.parametrize("location", ["keyword", "request_options", "feed_options"])
def test_user_agent_rejection_depends_on_presence(name, value, location):
    """The option is rejected if it is present at all, wherever it is passed, and the
    caller's options are not changed.
    """
    options = {name: value}
    kwargs = options if location == "keyword" else {location: options}
    with pytest.raises(TypeError, match=f"{name} is not supported by this SDK"):
        reject_unsupported_arguments(kwargs)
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
    with pytest.raises(TypeError, match=f"{name} is not supported by this SDK"):
        result = getattr(current_client.container, operation)(*args, **kwargs)
        if inspect.isawaitable(result):
            asyncio.run(result)
    current_client.get_handle.assert_not_called()
    current_client.execute.assert_not_called()
    current_client.execute_pages.assert_not_called()


@pytest.mark.parametrize("suffix", [None, "", "alpha-orders", "a-b_c.d~E9" + "x" * 15])
@pytest.mark.parametrize("from_connection_string", [False, True])
def test_current_path_constructor_keeps_supported_suffix(construct_client, monkeypatch, suffix, from_connection_string):
    """user_agent_suffix is kept in the client settings.

    An empty or missing suffix leaves no client settings at all.
    """
    monkeypatch.setenv("AZURE_HTTP_USER_AGENT", "alpha-platform")
    client = construct_client(user_agent_suffix=suffix, from_connection_string=from_connection_string)
    config = client._adapter._client_config
    if suffix:
        assert config.user_agent_suffix == suffix
    else:
        assert config is None
    reject_unsupported_arguments({})


@pytest.mark.parametrize("suffix", ["shop app", "x" * 26, "caf\u00e9", "orders/west"])
@pytest.mark.parametrize("from_connection_string", [False, True])
def test_constructor_rejects_invalid_suffix(construct_client, suffix, from_connection_string):
    """An invalid user_agent_suffix fails when the client is created, not at its first request."""
    with pytest.raises(ValueError, match="user_agent_suffix .* is not valid: it must be at most 25 characters"):
        construct_client(user_agent_suffix=suffix, from_connection_string=from_connection_string)
