# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Checks the User-Agent options.

user_agent, user_agent_overwrite and user_agent_use_env are rejected, and the error
points to user_agent_suffix instead. user_agent_suffix is checked when the client is
created.
"""

import asyncio
import inspect
from unittest.mock import Mock

import pytest

import azure.cosmos.cosmos_client as sync_client
import azure.cosmos.aio._cosmos_client as async_client
from azure.cosmos._connection_policy import reject_unsupported_client_arguments

from common._stand_in_extension import FailingExtension, call_operation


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


@pytest.fixture(params=[sync_client, async_client], ids=["sync", "async"])
def client_module(request):
    """Run each test with the sync client module and then the async one."""
    return request.param


@pytest.mark.parametrize("name,value", UNSUPPORTED_SETTINGS)
@pytest.mark.parametrize("from_connection_string", [False, True])
def test_constructor_rejects_user_agent_controls_before_any_setup(
    client_module, monkeypatch, name, value, from_connection_string
):
    """The client constructor rejects each User-Agent option before any setup.

    Any value counts, including None. The error mentions
    user_agent_suffix, and the caller's value is not changed.
    """
    item_client = Mock(side_effect=AssertionError("Item client must not be created"))
    monkeypatch.setattr(client_module, "ItemOperationClient", item_client)
    kwargs = {name: value}

    with pytest.raises(TypeError, match=f"{name} is not supported by this SDK") as error:
        if from_connection_string:
            client_module.CosmosClient.from_connection_string(
                "AccountEndpoint=https://user-agent.invalid;AccountKey=ZmFrZQ==;", **kwargs
            )
        else:
            client_module.CosmosClient("https://user-agent.invalid", "ZmFrZQ==", **kwargs)
    assert "user_agent_suffix" in str(error.value)
    item_client.assert_not_called()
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
        reject_unsupported_client_arguments(kwargs)
    assert options == {name: value}
    if location != "keyword":
        assert kwargs[location] is options



@pytest.mark.parametrize("async_mode", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("name", ["user_agent", "user_agent_overwrite", "user_agent_use_env"])
@pytest.mark.parametrize("operation,args", [("read_item", ("order-42",)), ("query_items", ("SELECT * FROM c",))])
def test_public_operations_reject_user_agent_before_work(async_mode, name, operation, args):
    """read_item and query_items reject the User-Agent options before any work.

    No request is sent.
    """
    kwargs = {name: None}
    if operation == "read_item":
        kwargs["partition_key"] = "customer-17"
    extension = FailingExtension()
    with pytest.raises(TypeError, match=name):
        call_operation(async_mode, "container", operation, args, kwargs, extension)
    assert extension.calls == []


def _construct(client_module, from_connection_string, **kwargs):
    if from_connection_string:
        return client_module.CosmosClient.from_connection_string(
            "AccountEndpoint=https://user-agent.invalid;AccountKey=ZmFrZQ==;", **kwargs
        )
    return client_module.CosmosClient("https://user-agent.invalid", "ZmFrZQ==", **kwargs)


@pytest.mark.parametrize("suffix", [None, "", "alpha-orders", "a-b_c.d~E9" + "x" * 15])
@pytest.mark.parametrize("from_connection_string", [False, True])
def test_constructor_keeps_supported_suffix(client_module, suffix, from_connection_string):
    """A suffix of up to 25 letters, digits, '-', '_', '.' or '~' is kept in the client settings."""
    client = _construct(client_module, from_connection_string, user_agent_suffix=suffix)
    try:
        # pylint: disable=protected-access
        assert client.client_connection.item_client._config["user_agent_suffix"] == suffix
    finally:
        result = client.close()
        if inspect.isawaitable(result):
            asyncio.run(result)


@pytest.mark.parametrize("suffix", ["shop app", "x" * 26, "caf\u00e9", "orders/west"])
@pytest.mark.parametrize("from_connection_string", [False, True])
def test_constructor_rejects_invalid_suffix(client_module, monkeypatch, suffix, from_connection_string):
    """An invalid user_agent_suffix fails when the client is created, not at its first request."""
    item_client = Mock(side_effect=AssertionError("Item client must not be created"))
    monkeypatch.setattr(client_module, "ItemOperationClient", item_client)
    with pytest.raises(ValueError, match="user_agent_suffix .* is not valid: it must be at most 25 characters"):
        _construct(client_module, from_connection_string, user_agent_suffix=suffix)
    item_client.assert_not_called()


@pytest.mark.parametrize("suffix", [5, b"alpha", ["alpha"]])
def test_constructor_rejects_suffix_that_is_not_a_string(client_module, suffix):
    """A user_agent_suffix that is not a string or None raises TypeError when the client is created."""
    with pytest.raises(TypeError, match="user_agent_suffix must be a string or None"):
        _construct(client_module, False, user_agent_suffix=suffix)
