# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Tests for getting a database client from a Cosmos client.

Getting a database client is a local step. It does not check that the database
exists and sends no request. Every test checks that the connection and the adapter
recorded no calls.

The returned client always belongs to the client it was asked from. A database
client from elsewhere can be passed in, but the result is a new client that uses
this client's connection, and the original is left unchanged.
"""

import asyncio
import inspect
from collections import UserDict
from types import MappingProxyType
from typing import Any, Mapping, Union, get_type_hints
from unittest.mock import MagicMock

import pytest

from azure.cosmos import CosmosClient, DatabaseProxy
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from azure.cosmos.aio import DatabaseProxy as AsyncDatabaseProxy
from azure.cosmos._helpers._client_context import CosmosClientContext


@pytest.fixture(
    params=[(CosmosClient, DatabaseProxy), (AsyncCosmosClient, AsyncDatabaseProxy)],
    ids=["sync", "aio"],
)
def client_and_proxy_type(request):
    """Build a sync or async Cosmos client without running its constructor, so nothing
    connects and no credentials are needed. Its connection, adapter and inference
    client are mocks. After each test, check that none of them recorded any calls.
    """
    client_type, proxy_type = request.param
    client = client_type.__new__(client_type)
    client._response_state = MagicMock()
    client._response_state.url_connection = "https://example.invalid"
    client._client_context = CosmosClientContext(MagicMock())
    client._inference_client = MagicMock()
    yield client, proxy_type

    assert client._response_state.mock_calls == []
    assert client._client_context.adapter.mock_calls == []
    assert client._inference_client.mock_calls == []


@pytest.mark.parametrize("mapping_type", [dict, UserDict, MappingProxyType])
@pytest.mark.parametrize("database_id", ["sales", 123, 0, False, 1.5, "00123"])
def test_properties_id_is_converted_to_string_rust(client_and_proxy_type, database_id, mapping_type):
    """When the database is given as properties, the client is named by the string form
    of its id, and the caller's properties are not changed.

    The properties are given as a dict, a dictionary-like mapping and a read-only
    mapping. The ids include values that are not strings, such as 0 and False, which
    are converted rather than rejected. "00123" keeps its leading zeros. No
    properties are stored on the new client.
    """
    client, proxy_type = client_and_proxy_type
    properties = mapping_type({"id": database_id, "_rid": "unused"})

    database = client.get_database_client(database=properties)

    assert isinstance(database, proxy_type)
    assert not inspect.isawaitable(database)
    assert database.id == str(database_id)
    assert database.database_link == f"dbs/{database_id}"
    assert database._response_state is client._response_state
    assert database._properties is None
    assert properties == {"id": database_id, "_rid": "unused"}
    assert client._response_state.mock_calls == []


@pytest.mark.parametrize("database_id", ["Sales", "00123"])
def test_string_name_is_preserved_rust(client_and_proxy_type, database_id):
    """A database name is used exactly as given, including letter case and leading
    zeros. Each call returns a separate client.
    """
    client, proxy_type = client_and_proxy_type

    database = client.get_database_client(database_id)
    another_database = client.get_database_client(database_id)

    assert isinstance(database, proxy_type)
    assert database is not another_database
    assert database.id == database_id
    assert database.database_link == f"dbs/{database_id}"
    assert database._response_state is client._response_state
    assert database._properties is None
    assert client._response_state.mock_calls == []


def test_existing_proxy_creates_new_proxy_on_calling_client_rust(client_and_proxy_type):
    """A database client from another connection gives a new client with the same name.
    It uses this client's connection and context and has no stored properties. The
    original keeps its own connection, context and properties.
    """
    client, proxy_type = client_and_proxy_type
    original_connection = MagicMock()
    original_context = CosmosClientContext(MagicMock())
    original_properties = {"id": "sales", "_rid": "unused"}
    original = proxy_type(
        original_connection, "sales", properties=original_properties, _client_context=original_context
    )

    database = client.get_database_client(original)

    assert isinstance(database, proxy_type)
    assert database is not original
    assert database.id == original.id
    assert database._response_state is client._response_state
    assert database._client_context is client._client_context
    assert database._inference_client is client._inference_client
    assert database._properties is None
    assert original._response_state is original_connection
    assert original._client_context is original_context
    assert original._properties is original_properties
    assert client._response_state.mock_calls == []
    assert original_connection.mock_calls == []
    assert original_context.adapter.mock_calls == []


def test_missing_id_still_raises_key_error_rust(client_and_proxy_type):
    """Properties without an id raise KeyError, as in earlier SDK versions."""
    client, _ = client_and_proxy_type

    with pytest.raises(KeyError, match="id"):
        client.get_database_client({})

    assert client._response_state.mock_calls == []


@pytest.mark.parametrize("database, message", [
    ("", "got an empty string"),
    ({"id": ""}, "got an empty string"),
    (UserDict(id=""), "got an empty string"),
    ({"id": None}, "has 'id': None"),
    (UserDict(id=None), "has 'id': None"),
])
def test_empty_or_none_id_raises_value_error_rust(client_and_proxy_type, database, message):
    """An empty name, or properties whose id is None, raise ValueError at once.
    The mistake is reported here, not later as a 404 or a confusing error on the
    first request.
    """
    client, _ = client_and_proxy_type

    with pytest.raises(ValueError, match=rf"^get_database_client\(\) needs a database ID; .*{message}"):
        client.get_database_client(database)


def test_database_client_with_empty_id_raises_value_error_rust(client_and_proxy_type):
    """A database client whose id is empty is rejected the same way as an empty name."""
    client, proxy_type = client_and_proxy_type
    other = proxy_type(MagicMock(), "", _client_context=CosmosClientContext(MagicMock()))

    with pytest.raises(ValueError, match=r"^get_database_client\(\) needs a database ID; got an empty string"):
        client.get_database_client(other)


@pytest.mark.parametrize("input_form", ["name", "properties", "proxy"])
def test_calling_client_context_reaches_container_rust(client_and_proxy_type, input_form):
    """Whatever form the database is given in, a container reached through it uses this
    client's connection, context and inference client. Neither call needs to be
    awaited, even on the async client.
    """
    client, proxy_type = client_and_proxy_type
    if input_form == "name":
        source = "sales"
    elif input_form == "properties":
        source = {"id": "sales"}
    else:
        source = proxy_type(MagicMock(), "sales", _client_context=CosmosClientContext(MagicMock()))

    database = client.get_database_client(source)
    container = database.get_container_client("orders")

    assert not inspect.isawaitable(database)
    assert not inspect.isawaitable(container)
    assert database._client_context is client._client_context
    assert container._client_context is client._client_context
    assert database._inference_client is client._inference_client
    assert container._inference_client is client._inference_client
    assert container._response_state is client._response_state


@pytest.mark.parametrize("database", [None, 123, []])
def test_invalid_top_level_input_still_raises_type_error_rust(client_and_proxy_type, database):
    """None, a number or a list raise TypeError, as in earlier SDK versions."""
    client, _ = client_and_proxy_type

    with pytest.raises(TypeError):
        client.get_database_client(database)


def test_opposite_proxy_family_is_not_accepted_rust(client_and_proxy_type):
    """A database client of the other kind (async given to a sync client, or the
    reverse) raises TypeError, and the rejected client is not used.
    """
    client, proxy_type = client_and_proxy_type
    other_proxy_type = AsyncDatabaseProxy if proxy_type is DatabaseProxy else DatabaseProxy
    other_connection = MagicMock()
    other_context = CosmosClientContext(MagicMock())
    other_database = other_proxy_type(other_connection, "sales", _client_context=other_context)

    with pytest.raises(TypeError):
        client.get_database_client(other_database)

    assert other_connection.mock_calls == []
    assert other_context.adapter.mock_calls == []


def test_public_signature_describes_mapping_and_local_return_rust(client_and_proxy_type):
    """The method takes one required database argument, by position or by name. Its
    type allows a name, a database client or any mapping of properties. It returns
    the matching database client type and is not async.
    """
    client, proxy_type = client_and_proxy_type
    method = type(client).get_database_client
    annotations = get_type_hints(method)
    parameters = inspect.signature(method).parameters

    assert list(parameters) == ["self", "database"]
    assert parameters["database"].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
    assert parameters["database"].default is inspect.Parameter.empty
    assert annotations["database"] == Union[str, proxy_type, Mapping[str, Any]]
    assert annotations["return"] is proxy_type
    assert not inspect.iscoroutinefunction(method)


@pytest.mark.parametrize("database", [{"id": None}, UserDict(id=None)])
def test_delete_database_rejects_none_id_rust(client_and_proxy_type, database):
    """Deleting a database given as properties whose id is None raises ValueError and
    sends nothing, instead of deleting a database named "None".
    """
    client, _ = client_and_proxy_type

    with pytest.raises(ValueError, match="needs a database ID; the properties mapping has 'id': None"):
        result = client.delete_database(database)
        if inspect.isawaitable(result):
            asyncio.run(result)
