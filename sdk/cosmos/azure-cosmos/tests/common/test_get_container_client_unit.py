# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Tests for getting a container client from a database client.

Getting a container client is a local step. It does not check that the container
exists and sends no request. Every test checks that the connection and the adapter
recorded no calls.

The returned client always belongs to this database, whatever form the container is
given in, and anything passed in is left unchanged.
"""

import inspect
from collections import UserDict
from collections.abc import Mapping
from typing import get_args, get_origin, get_type_hints
from unittest.mock import MagicMock

import pytest

from azure.cosmos import ContainerProxy, DatabaseProxy
from azure.cosmos.aio import ContainerProxy as AsyncContainerProxy
from azure.cosmos.aio import DatabaseProxy as AsyncDatabaseProxy
from azure.cosmos._helpers._client_context import CosmosClientContext


@pytest.fixture(
    params=[(DatabaseProxy, ContainerProxy), (AsyncDatabaseProxy, AsyncContainerProxy)],
    ids=["sync", "aio"],
)
def database_and_proxy_type(request, adapter_name):
    """Build a sync or async database client with a mock connection and a mock adapter.
    After each test, check that neither recorded any calls and that no response
    headers were stored, which shows the call stayed local.
    """
    database_type, proxy_type = request.param
    connection = MagicMock()
    adapter = MagicMock()
    adapter.name = adapter_name
    context = CosmosClientContext(adapter)
    database = database_type(connection, "sales", _client_context=context)
    yield database, proxy_type
    assert connection.mock_calls == []
    assert adapter.mock_calls == []
    assert not context.response_state.last_response_headers


@pytest.fixture(params=["core-python", "rust"], ids=["old", "current"])
def adapter_name(request):
    """Run each test with the adapter names of both request paths, so the result does
    not depend on the request path.
    """
    return request.param


@pytest.mark.parametrize("mapping_type", [dict, UserDict])
@pytest.mark.parametrize("container_id", ["orders", 123, 0, None, False, 1.5, "00123"])
def test_properties_id_is_converted_to_string_rust(database_and_proxy_type, mapping_type, container_id):
    """When the container is given as properties, the client is named by the string
    form of its id, and the caller's properties are not changed.

    The ids include values that are not strings, such as 0 and False, which must not
    be treated as missing. "00123" keeps its leading zeros. The client belongs to
    this database and shares its connection and context.
    """
    database, proxy_type = database_and_proxy_type
    properties = mapping_type(id=container_id, _rid="unused", partitionKey={"paths": ["/tenant"]})
    original = dict(properties)

    container = database.get_container_client(container=properties)

    assert isinstance(container, proxy_type)
    assert not inspect.isawaitable(container)
    assert container.id == str(container_id)
    assert isinstance(container.id, str)
    assert container.container_link == f"dbs/sales/colls/{container_id}"
    assert container.client_connection is database.client_connection
    assert container._client_context is database._client_context
    assert properties == original


@pytest.mark.parametrize("name", ["Orders", "00123", "does-not-exist"])
def test_string_name_is_preserved_without_checking_existence_rust(database_and_proxy_type, name):
    """A container name is used exactly as given, including letter case and leading
    zeros, and the call does not check that the container exists. On the async
    client, the method is not async and its result does not need to be awaited.
    """
    database, proxy_type = database_and_proxy_type

    container = database.get_container_client(name)

    assert isinstance(container, proxy_type)
    assert container.id == name
    assert container.container_link == f"dbs/sales/colls/{name}"
    assert container._client_context is database._client_context
    assert not inspect.isawaitable(container)
    assert not inspect.iscoroutinefunction(database.get_container_client)


def test_existing_proxy_creates_new_proxy_under_current_database_rust(database_and_proxy_type):
    """A container client from another database gives a new client with the same name
    under this database. The original client still points to its own database,
    connection and context.
    """
    database, proxy_type = database_and_proxy_type
    original_connection = MagicMock()
    original_context = CosmosClientContext(MagicMock())
    original = proxy_type(original_connection, "dbs/other", "orders", _client_context=original_context)

    container = database.get_container_client(original)

    assert isinstance(container, proxy_type)
    assert container is not original
    assert container.id == original.id
    assert container.container_link == "dbs/sales/colls/orders"
    assert container.client_connection is database.client_connection
    assert container._client_context is database._client_context
    assert original.container_link == "dbs/other/colls/orders"
    assert original.client_connection is original_connection
    assert original._client_context is original_context
    assert original_connection.mock_calls == []
    assert original_context.adapter.mock_calls == []


@pytest.mark.parametrize("mapping_type", [dict, UserDict])
def test_missing_id_still_raises_key_error_rust(database_and_proxy_type, mapping_type):
    """Properties without an id raise KeyError, for both a plain dictionary and a
    dictionary-like mapping. Earlier SDK versions raised KeyError too.
    """
    database, _ = database_and_proxy_type

    with pytest.raises(KeyError, match="id"):
        database.get_container_client(mapping_type())


def test_id_conversion_errors_propagate_rust(database_and_proxy_type):
    """An error raised while turning the id into a string reaches the caller unchanged.
    """
    database, _ = database_and_proxy_type
    error = ValueError("cannot stringify ID")

    class InvalidId:
        def __str__(self):
            raise error

    with pytest.raises(ValueError) as raised:
        database.get_container_client({"id": InvalidId()})

    assert raised.value is error


@pytest.mark.parametrize("args, kwargs", [
    ((), {}),
    (("orders", "extra"), {}),
    (("orders",), {"container": "other"}),
    (("orders",), {"timeout": None}),
    (("orders",), {"initial_headers": None}),
    (("orders",), {"response_hook": None}),
    (("orders",), {"session_token": None}),
])
def test_invalid_arguments_fail_without_io_rust(database_and_proxy_type, args, kwargs):
    """Calls that do not match the method's parameters raise TypeError. These include a
    missing container, an extra positional value, the container given twice, and
    request options such as timeout, initial_headers, response_hook and
    session_token, which this local call does not accept.
    """
    database, _ = database_and_proxy_type

    with pytest.raises(TypeError):
        database.get_container_client(*args, **kwargs)


def test_annotation_accepts_general_properties_mappings_rust(database_and_proxy_type):
    """The container parameter's type allows any mapping of properties, not only a
    plain dict.
    """
    database, _ = database_and_proxy_type
    annotation = get_type_hints(database.get_container_client)["container"]
    assert any(get_origin(argument) is Mapping for argument in get_args(annotation))
