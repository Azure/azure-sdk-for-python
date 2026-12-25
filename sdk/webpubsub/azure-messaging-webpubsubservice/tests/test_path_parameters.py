# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
import inspect
import json
from typing import get_type_hints
from unittest.mock import Mock, AsyncMock
from urllib.parse import parse_qs, quote, urlsplit

import jwt
import pytest
from azure.core.credentials import AccessToken, AzureKeyCredential
from azure.core.exceptions import HttpResponseError
from azure.messaging.webpubsubservice import WebPubSubServiceClient
from azure.messaging.webpubsubservice.aio import WebPubSubServiceClient as AsyncWebPubSubServiceClient

OPERATIONS = [
    ("send_to_user", "user_id", {"message": "message"}),
    ("close_user_connections", "user_id", {}),
    ("add_user_to_group", "user_id", {"group": "group"}),
    ("remove_user_from_group", "user_id", {"group": "group"}),
    ("add_user_to_group", "group", {"user_id": "user"}),
    ("send_to_group", "group", {"message": "message"}),
    ("close_connection", "connection_id", {}),
    ("grant_permission", "permission", {"connection_id": "connection"}),
]


@pytest.mark.parametrize("client_type", [WebPubSubServiceClient, AsyncWebPubSubServiceClient])
@pytest.mark.parametrize(
    "operation",
    [
        "generate_client_token",
        "list_connections_in_group",
        "check_permission",
        "add_connections_to_groups",
        "_add_connections_to_groups",
        "remove_connections_from_groups",
        "_remove_connections_from_groups",
        "get_service_status",
    ],
)
def test_hidden_operations_are_not_public(client_type, operation):
    client = client_type("https://example.test", "hub", AzureKeyCredential("local-test-key"))
    assert not hasattr(client_type, operation)
    assert not hasattr(client, operation)
    assert operation not in dir(client)


@pytest.mark.asyncio
@pytest.mark.parametrize("status,expected", [(200, True), (404, False)])
@pytest.mark.parametrize(
    "client_type,mock_type", [(WebPubSubServiceClient, Mock), (AsyncWebPubSubServiceClient, AsyncMock)]
)
async def test_has_permission_uses_generated_operation(client_type, mock_type, status, expected):
    transport = mock_type()
    transport.send.return_value = Mock(status_code=status, headers={}, content_type=None)
    transport.send.return_value.text.return_value = ""
    client = client_type("https://example.test", "hub", AzureKeyCredential("local-test-key"), transport=transport)
    result = client.has_permission("sendToGroup", "connection", target_name="group")
    if client_type is AsyncWebPubSubServiceClient:
        result = await result
    assert result is expected
    request = transport.send.call_args.args[0]
    assert urlsplit(request.url).path == "/api/hubs/hub/permissions/sendToGroup/connections/connection"
    assert parse_qs(urlsplit(request.url).query)["targetName"] == ["group"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "client_type,mock_type",
    [(WebPubSubServiceClient, Mock), (AsyncWebPubSubServiceClient, AsyncMock)],
    ids=["sync", "async"],
)
@pytest.mark.parametrize(
    "operation,method,status", [("grant_permission", "PUT", 200), ("revoke_permission", "DELETE", 204)]
)
async def test_permission_operations_keep_string_parameter(client_type, mock_type, operation, method, status):
    transport = mock_type()
    transport.send.return_value = Mock(status_code=status, headers={}, content_type=None)
    transport.send.return_value.text.return_value = ""
    client = client_type("https://example.test", "hub", AzureKeyCredential("local-test-key"), transport=transport)

    assert get_type_hints(getattr(client_type, operation))["permission"] is str
    result = getattr(client, operation)("sendToGroup", "connection", target_name="group")
    if client_type is AsyncWebPubSubServiceClient:
        result = await result
    assert result is None
    request = transport.send.call_args.args[0]
    assert request.method == method
    assert urlsplit(request.url).path == "/api/hubs/hub/permissions/sendToGroup/connections/connection"
    assert parse_qs(urlsplit(request.url).query)["targetName"] == ["group"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "client_type,mock_type",
    [(WebPubSubServiceClient, Mock), (AsyncWebPubSubServiceClient, AsyncMock)],
    ids=["sync", "async"],
)
async def test_permission_error_preserves_service_error(client_type, mock_type):
    data = {"code": "InvalidPermission", "message": "The requested permission is unsupported."}
    response = Mock(
        status_code=400,
        reason="Bad Request",
        headers={"content-type": "application/json"},
        content_type="application/json",
    )
    response.text.return_value = json.dumps(data)
    response.json.return_value = data
    transport = mock_type()
    transport.send.return_value = response
    client = client_type("https://example.test", "hub", AzureKeyCredential("local-test-key"), transport=transport)

    with pytest.raises(HttpResponseError, match="The requested permission is unsupported") as exc:
        result = client.grant_permission("unsupported", "connection", target_name="group")
        if client_type is AsyncWebPubSubServiceClient:
            await result

    assert exc.value.status_code == 400
    assert exc.value.error is not None
    assert exc.value.error.code == "InvalidPermission"


@pytest.mark.parametrize("name", ["ErrorDetail", "InnerError", "MessageContentType", "WebPubSubPermission"])
def test_generated_types_are_not_public(name):
    from azure.messaging.webpubsubservice import models

    assert not hasattr(models, name)
    assert name not in models.__all__


@pytest.mark.parametrize("value", [".", ".."])
@pytest.mark.parametrize("operation,parameter,arguments", OPERATIONS)
def test_rejects_dot_segments(value, operation, parameter, arguments):
    transport = Mock()
    transport.send.side_effect = AssertionError("A request was sent.")
    client = WebPubSubServiceClient(
        "https://example.test",
        "hub",
        AzureKeyCredential("local-test-key-for-path-parameters-only"),
        transport=transport,
    )
    with pytest.raises(ValueError, match=f"^{parameter} cannot be"):
        getattr(client, operation)(**arguments, **{parameter: value})

    transport.send.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("value", [".", ".."])
@pytest.mark.parametrize("operation,parameter,arguments", OPERATIONS)
async def test_rejects_dot_segments_async(value, operation, parameter, arguments):
    transport = AsyncMock()
    transport.send.side_effect = AssertionError("A request was sent.")
    client = AsyncWebPubSubServiceClient(
        "https://example.test",
        "hub",
        AzureKeyCredential("local-test-key-for-path-parameters-only"),
        transport=transport,
        reverse_proxy_endpoint="https://proxy.test",
    )
    with pytest.raises(ValueError, match=f"^{parameter} cannot be"):
        await getattr(client, operation)(**arguments, **{parameter: value})

    transport.send.assert_not_called()


@pytest.mark.parametrize("value", [".", ".."])
def test_rejects_hub_dot_segments(value):
    transport = Mock()
    transport.send.side_effect = AssertionError("A request was sent.")
    with pytest.raises(ValueError, match="^hub cannot be"):
        WebPubSubServiceClient(
            "https://example.test",
            value,
            AzureKeyCredential("local-test-key-for-path-parameters-only"),
            transport=transport,
        )
    transport.send.assert_not_called()


@pytest.mark.parametrize("client_type", [WebPubSubServiceClient, AsyncWebPubSubServiceClient])
@pytest.mark.parametrize("value", [".", ".."])
def test_rejects_group_before_iteration(client_type, value):
    client = client_type("https://example.test", "hub", AzureKeyCredential("local-test-key"), transport=Mock())
    with pytest.raises(ValueError, match="^group cannot be"):
        client.list_connections(group=value)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "client_type,mock_type",
    [(WebPubSubServiceClient, Mock), (AsyncWebPubSubServiceClient, AsyncMock)],
    ids=["sync", "async"],
)
@pytest.mark.parametrize("with_callback", [False, True], ids=["default", "json-page-callback"])
async def test_valid_group_pages_lazily(client_type, mock_type, with_callback):
    def page(data):
        response = Mock(status_code=200, headers={"content-type": "application/json"}, content_type="application/json")
        response.text.return_value = json.dumps(data)
        response.json.return_value = data
        return response

    first = [{"connectionId": "first", "userId": None, "metadata": {"source": "service"}}]
    second = [{"connectionId": "second"}]
    received_pages = []

    def transform_page(items):
        received_pages.append(json.loads(json.dumps(items)))
        return [dict(item, userId="callback-user") for item in items]

    transport = mock_type()
    transport.send.side_effect = [
        page({"value": first, "nextLink": "https://example.test/api/next?continuationToken=abc"}),
        page({"value": second}),
    ]
    client = client_type(
        "https://example.test",
        "hub",
        AzureKeyCredential("local-test-key-for-path-parameters-only"),
        transport=transport,
    )
    from azure.messaging.webpubsubservice import GroupMember

    options = {"cls": transform_page} if with_callback else {}
    members = client.list_connections(group="team.blue", top=2, **options)
    transport.send.assert_not_called()
    assert not received_pages
    if client_type is AsyncWebPubSubServiceClient:
        result = [member async for member in members]
    else:
        result = list(members)
    assert [member.connection_id for member in result] == ["first", "second"]
    assert all(isinstance(member, GroupMember) for member in result)
    assert len(set(result)) == 2
    assert transport.send.call_count == 2
    assert received_pages == ([first, second] if with_callback else [])
    assert [member.user_id for member in result] == (["callback-user"] * 2 if with_callback else [None, None])


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "client_type,mock_type",
    [(WebPubSubServiceClient, Mock), (AsyncWebPubSubServiceClient, AsyncMock)],
    ids=["sync", "async"],
)
async def test_list_connections_by_page_preserves_released_page_type(client_type, mock_type):
    def page(data):
        response = Mock(status_code=200, headers={"content-type": "application/json"}, content_type="application/json")
        response.json.return_value = data
        response.text.return_value = json.dumps(data)
        return response

    transport = mock_type()
    transport.send.return_value = page({"value": [{"connectionId": "first"}]})
    client = client_type("https://example.test", "hub", AzureKeyCredential("local-test-key"), transport=transport)
    callbacks = []

    def transform_page(items):
        callbacks.append(json.loads(json.dumps(items)))
        return (dict(item, userId="callback-user") for item in items)

    pages = client.list_connections(group="group", cls=transform_page).by_page()
    transport.send.assert_not_called()
    if client_type is AsyncWebPubSubServiceClient:
        first_page = await pages.__anext__()
        assert inspect.isasyncgen(first_page)
        first_members = [member async for member in first_page]
    else:
        first_page = next(pages)
        assert isinstance(first_page, list)
        assert first_page[0].connection_id == "first"
        assert [member.connection_id for member in first_page] == ["first"]
        first_members = first_page
        assert [member.connection_id for member in first_page] == ["first"]

    assert [member.connection_id for member in first_members] == ["first"]
    assert [member.user_id for member in first_members] == ["callback-user"]
    assert callbacks == [[{"connectionId": "first"}]]
    assert transport.send.call_count == 1


def test_group_member_keeps_released_identity_and_read_only_properties():
    from azure.messaging.webpubsubservice import GroupMember, models

    first = GroupMember(connection_id="first", user_id="user")
    second = GroupMember(connection_id="first", user_id="user")
    assert not hasattr(models, "GroupMember")
    assert first != second
    assert len({first, second}) == 2
    with pytest.raises(AttributeError):
        first.connection_id = "other"
    with pytest.raises(AttributeError):
        first.user_id = "other"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "protocol,prefix", [("Default", "client"), ("MQTT", "clients/mqtt"), ("SocketIO", "clients/socketio")]
)
@pytest.mark.parametrize("hub,segment", [("team/42", "team%2F42"), ("%2e%2e", "%252e%252e")])
async def test_client_url_and_audience_use_one_hub_segment(protocol, prefix, hub, segment):
    endpoint = "https://example.test"
    credential = AzureKeyCredential("local-test-key-for-path-parameters-only")
    client = WebPubSubServiceClient(endpoint, hub, credential)
    async_client = AsyncWebPubSubServiceClient(endpoint, hub, credential)
    path = f"/{prefix}/hubs/{segment}"
    for response in (
        client.get_client_access_token(client_protocol=protocol),
        await async_client.get_client_access_token(client_protocol=protocol),
    ):
        assert response["baseUrl"] == "wss://example.test" + path
        assert urlsplit(response["url"]).path == path
        jwt.decode(
            response["token"],
            credential.key,
            algorithms=["HS256"],
            audience=endpoint + path,
            options={"require": ["aud"]},
        )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "headers,expected_accept",
    [(None, "application/json, text/json"), ({"accept": "application/json"}, "application/json")],
    ids=["default-accept", "caller-accept"],
)
async def test_service_issued_token_uses_same_hub_segment_as_client_url(headers, expected_accept):
    response = Mock(status_code=200, headers={"content-type": "application/json"}, content_type="application/json")
    response.text.return_value = '{"token":"test-token"}'
    response.json.return_value = {"token": "test-token"}
    for client_type, mock_type in ((WebPubSubServiceClient, Mock), (AsyncWebPubSubServiceClient, AsyncMock)):
        credential = mock_type(spec=["get_token"])
        credential.get_token.return_value = AccessToken("test-token", 4102444800)
        transport = mock_type()
        transport.send.return_value = response
        client = client_type("https://example.test", "team/42", credential, transport=transport)
        result = client.get_client_access_token(
            user_id="alice", roles=["webpubsub.sendToGroup"], groups=["team"], minutes_to_expire=10, headers=headers
        )
        if client_type is AsyncWebPubSubServiceClient:
            result = await result
        assert urlsplit(transport.send.call_args.args[0].url).path == "/api/hubs/team%2F42/:generateToken"
        assert transport.send.call_args.args[0].headers["Accept"] == expected_accept
        query = parse_qs(urlsplit(transport.send.call_args.args[0].url).query)
        assert query["userId"] == ["alice"]
        assert query["role"] == ["webpubsub.sendToGroup"]
        assert query["group"] == ["team"]
        assert query["minutesToExpire"] == ["10"]
        assert result["token"] == "test-token"
        assert result["baseUrl"] == "wss://example.test/client/hubs/team%2F42"


class RequestCaptured(Exception):
    pass


def test_preserves_token_query_parameters():
    def capture(request):
        query = parse_qs(urlsplit(request.http_request.url).query)
        assert query["userId"] == ["."]
        assert query["group"] == [".."]
        raise RequestCaptured()

    credential = Mock(spec=["get_token"])
    credential.get_token.return_value = AccessToken("test-token", 4102444800)
    client = WebPubSubServiceClient("https://example.test", "hub", credential)
    with pytest.raises(RequestCaptured):
        client.get_client_access_token(user_id=".", groups=[".."], raw_request_hook=capture)


@pytest.mark.parametrize("value", ["alice.smith", "a..b", "...", "%2e%2e"])
def test_preserves_ordinary_ids(value):
    def capture(request):
        assert urlsplit(request.http_request.url).path == "/api/hubs/hub/users/" + quote(value, safe="") + "/:send"
        raise RequestCaptured()

    client = WebPubSubServiceClient(
        "https://example.test", "hub", AzureKeyCredential("local-test-key-for-path-parameters-only")
    )
    with pytest.raises(RequestCaptured):
        client.send_to_user(value, "message", raw_request_hook=capture)


@pytest.mark.asyncio
@pytest.mark.parametrize("value", ["alice.smith", "a..b", "...", "%2e%2e"])
async def test_preserves_ordinary_ids_async(value):
    def capture(request):
        assert urlsplit(request.http_request.url).path == "/api/hubs/hub/users/" + quote(value, safe="") + "/:send"
        raise RequestCaptured()

    client = AsyncWebPubSubServiceClient(
        "https://example.test", "hub", AzureKeyCredential("local-test-key-for-path-parameters-only")
    )
    with pytest.raises(RequestCaptured):
        await client.send_to_user(value, "message", raw_request_hook=capture)
