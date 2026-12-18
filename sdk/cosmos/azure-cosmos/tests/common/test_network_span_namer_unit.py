# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Tests that the `network_span_namer` option is refused with a `TypeError` when the
client is created.

Each public operation refuses it too, before sending anything. The callback is never
called. The option is refused whether it is passed as a keyword, in `request_options`,
or in `feed_options`.
"""

from unittest.mock import Mock

import pytest

import azure.cosmos.cosmos_client as sync_client
import azure.cosmos.aio._cosmos_client as async_client
from azure.cosmos._connection_policy import reject_unsupported_client_arguments

from common._stand_in_extension import PUBLIC_OPERATIONS, FailingExtension, call_operation

ERROR = "network_span_namer is not supported by this SDK"


@pytest.fixture(params=[sync_client, async_client], ids=["sync", "async"])
def client_module(request):
    """Run each test with the sync client module and then the async one."""
    return request.param


@pytest.mark.parametrize("from_connection_string", [False, True])
@pytest.mark.parametrize("supplied_none", [False, True])
@pytest.mark.parametrize("tracing_enabled", [False, True])
def test_constructor_rejects_namer_before_client_setup(
    client_module, monkeypatch, from_connection_string, supplied_none, tracing_enabled
):
    """The client constructor refuses `network_span_namer` before it sets up the client,
    and never calls the callback.

    This also holds with tracing enabled and when using `from_connection_string`.
    """
    callback = Mock(side_effect=AssertionError("Callback must not be probed"))
    item_client = Mock(side_effect=AssertionError("Item client must not be created"))
    monkeypatch.setattr(client_module, "ItemOperationClient", item_client)
    kwargs = {
        "network_span_namer": None if supplied_none else callback,
        "tracing_options": {"enabled": tracing_enabled},
    }
    with pytest.raises(TypeError, match=ERROR):
        if from_connection_string:
            client_module.CosmosClient.from_connection_string(
                "AccountEndpoint=https://naming.invalid;AccountKey=ZmFrZQ==;", **kwargs
            )
        else:
            client_module.CosmosClient("https://naming.invalid", "ZmFrZQ==", **kwargs)
    callback.assert_not_called()
    item_client.assert_not_called()


@pytest.mark.parametrize("from_connection_string", [False, True])
@pytest.mark.parametrize("keyword,value", [
    ("tracing_attributes", {"bank.component": "orders"}), ("tracing_options", {"enabled": True}),
])
def test_operation_tracing_settings_are_not_client_options(client_module, from_connection_string, keyword, value):
    with pytest.raises(TypeError, match=keyword):
        if from_connection_string:
            client_module.CosmosClient.from_connection_string(
                "AccountEndpoint=https://naming.invalid;AccountKey=ZmFrZQ==;", **{keyword: value}
            )
        else:
            client_module.CosmosClient("https://naming.invalid", "ZmFrZQ==", **{keyword: value})


@pytest.mark.parametrize("value", [None, False, "orders-get"])
@pytest.mark.parametrize("location", ["keyword", "request_options", "feed_options"])
def test_rejection_depends_on_keyword_presence_not_value(value, location):
    """The option is refused whenever its key is present, even when its value is `None`
    or `False`.
    """
    options = {"network_span_namer": value}
    kwargs = options if location == "keyword" else {location: options}
    with pytest.raises(TypeError, match=ERROR):
        reject_unsupported_client_arguments(kwargs)


@pytest.mark.parametrize("async_mode", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("location", ["keyword", "request_options", "feed_options"])
@pytest.mark.parametrize("owner,operation,args", PUBLIC_OPERATIONS)
def test_public_operations_reject_namer_before_work(async_mode, location, owner, operation, args):
    """Every public operation refuses `network_span_namer`, whether it is passed as a
    keyword, in `request_options`, or in `feed_options`.

    Nothing is sent, the callback is not called, and the caller's options are left
    as they were.
    """
    callback = Mock(side_effect=AssertionError("Callback must not be probed"))
    options = {"network_span_namer": callback}
    kwargs = options if location == "keyword" else {location: options}
    kwargs = dict(kwargs, tracing_options={"enabled": False})
    if operation == "read_item":
        kwargs["partition_key"] = "customer-17"
    extension = FailingExtension()
    with pytest.raises(TypeError, match="network_span_namer" if location == "keyword" else location):
        call_operation(async_mode, owner, operation, args, kwargs, extension)
    callback.assert_not_called()
    assert extension.calls == []
    assert options == {"network_span_namer": callback}
