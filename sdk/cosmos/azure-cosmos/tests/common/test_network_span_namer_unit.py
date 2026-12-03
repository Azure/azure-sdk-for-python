# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Tests that the `network_span_namer` option is refused with a `TypeError` before any
request work.

The callback is never called. The option is refused in the client constructor and on
every operation, whether it is passed as a keyword, in `request_options`, or in
`feed_options`.
"""

import asyncio
import inspect
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from azure.cosmos._backend.capabilities import reject_unsupported_arguments
from common.test_connection_policy_unit import client_module  # pylint: disable=unused-import

ERROR = "network_span_namer is not supported by this SDK"


@pytest.mark.parametrize("from_connection_string", [False, True])
@pytest.mark.parametrize("supplied_none", [False, True])
@pytest.mark.parametrize("tracing_enabled", [False, True])
def test_constructor_rejects_namer_before_client_setup(
    client_module, monkeypatch, from_connection_string, supplied_none, tracing_enabled
):
    """The client constructor refuses `network_span_namer` before it builds a request
    adapter, and never calls the callback.

    This also holds with tracing enabled and when using `from_connection_string`.
    """
    callback = Mock(side_effect=AssertionError("Callback must not be probed"))
    adapter_factory = Mock(side_effect=AssertionError("The request adapter must not be built"))
    asynchronous = ".aio." in client_module.__name__
    monkeypatch.setattr(client_module, "make_async_backend" if asynchronous else "make_backend", adapter_factory)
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
    adapter_factory.assert_not_called()


@pytest.fixture
def current_client(client_module, monkeypatch):
    """Build a client whose client setup and send methods
    fail the test if they are called.
    """
    client = client_module.CosmosClient("https://naming.invalid", "ZmFrZQ==")
    asynchronous = ".aio." in client_module.__name__
    get_handle = (AsyncMock if asynchronous else Mock)(side_effect=AssertionError("Unexpected client setup"))
    execute = (AsyncMock if asynchronous else Mock)(side_effect=AssertionError("Unexpected execution"))
    execute_pages = Mock(side_effect=AssertionError("Unexpected paging"))
    monkeypatch.setattr(client._adapter, "_ensure_driver_handle", get_handle)
    monkeypatch.setattr(client._adapter, "execute", execute)
    monkeypatch.setattr(client._adapter, "execute_pages", execute_pages)
    database = client.get_database_client("sales")
    container = database.get_container_client("orders")
    try:
        yield SimpleNamespace(
            client=client,
            database=database,
            container=container,
            get_handle=get_handle,
            execute=execute,
            execute_pages=execute_pages,
        )
    finally:
        result = client.close()
        if asynchronous:
            asyncio.run(result)


@pytest.mark.parametrize("location", ["keyword", "request_options", "feed_options"])
@pytest.mark.parametrize(
    "target,args",
    [
        ("container.read_item", ("order-42",)),
        ("container.create_item", ({"id": "order-42", "customerId": "customer-17"},)),
        ("database.read", ()),
        ("client.create_database", ("sales",)),
        ("client.create_database_if_not_exists", ("sales",)),
        ("container.read_all_items", ()),
        ("container.query_items", ("SELECT * FROM c",)),
        ("container.query_items_change_feed", ()),
        ("client.list_databases", ()),
        ("client.query_databases", ("SELECT * FROM c",)),
        ("database.list_containers", ()),
        ("database.query_containers", ("SELECT * FROM c",)),
    ],
)
def test_public_operations_reject_namer_before_work(current_client, location, target, args):
    """Every public operation refuses `network_span_namer`, whether it is passed as a
    keyword, in `request_options`, or in `feed_options`.

    Nothing is set up or sent, the callback is not called, and the caller's options
    are left as they were.
    """
    callback = Mock(side_effect=AssertionError("Callback must not be probed"))
    options = {"network_span_namer": callback}
    kwargs = options if location == "keyword" else {location: options}
    kwargs = dict(kwargs, tracing_options={"enabled": False})
    if target == "container.read_item":
        kwargs["partition_key"] = "customer-17"
    owner, operation = target.split(".")
    call = getattr(getattr(current_client, owner), operation)
    with pytest.raises(TypeError, match=ERROR):
        result = call(*args, **kwargs)
        if inspect.isawaitable(result):
            asyncio.run(result)
    callback.assert_not_called()
    current_client.get_handle.assert_not_called()
    current_client.execute.assert_not_called()
    current_client.execute_pages.assert_not_called()
    assert options["network_span_namer"] is callback


def test_other_tracing_options_are_allowed():
    """Leaving `network_span_namer` out is fine, and other tracing options are still
    accepted.
    """
    reject_unsupported_arguments({})
    reject_unsupported_arguments(
        {"tracing_attributes": {"bank.component": "orders"}, "tracing_options": {"enabled": True}}
    )


@pytest.mark.parametrize("value", [None, False, "orders-get"])
@pytest.mark.parametrize("location", ["keyword", "request_options", "feed_options"])
def test_rejection_depends_on_keyword_presence_not_value(value, location):
    """The option is refused whenever its key is present, even when its value is `None`
    or `False`.
    """
    options = {"network_span_namer": value}
    kwargs = options if location == "keyword" else {location: options}
    with pytest.raises(TypeError, match=ERROR):
        reject_unsupported_arguments(kwargs)
