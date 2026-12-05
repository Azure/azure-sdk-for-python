# --------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for license information.
# --------------------------------------------------------------------------
import runpy
import subprocess
import sys
import time
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlparse

import jwt
import pytest
from azure.core.credentials import AccessToken, AzureKeyCredential
from azure.core.pipeline.policies import SansIOHTTPPolicy
from azure.core.rest import HttpRequest

from azure.messaging.webpubsubchatservice import (
    BuiltInChatRoles,
    WebPubSubChatServiceClient,
)
from azure.messaging.webpubsubchatservice.models import (
    ChatMessageUpdate,
    ChatPermission,
    ChatRoleCreateOrReplace,
    ChatRoomCreateOrReplace,
    ChatRoomMemberCreateOrReplace,
    ChatTopicCreateOrReplace,
    ChatTopicUpdate,
    HumanChatUserCreateOrReplace,
    MessageContent,
)



ACCESS_KEY = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789ABCDEFGH"
ENDPOINT = "https://example.webpubsub.azure.com"
HUB = "chat"
CHAT_ROLES = ["webpubsub.getGroupState", "webpubsub.setGroupState"]


class RequestCaptured(Exception):
    pass


@pytest.mark.parametrize(
    "operation_name,arguments",
    [
        ("list_roles", ()),
        ("list_messages", ("conversation",)),
        ("list_room_members", ("room",)),
        ("list_rooms", ()),
        ("list_users", ()),
        ("list_topics", ("room",)),
    ],
)
def test_max_page_size_uses_original_wire_name(operation_name, arguments):
    def capture(pipeline_request):
        query = parse_qs(urlparse(pipeline_request.http_request.url).query)
        assert query["maxpagesize"] == ["7"]
        assert "max_page_size" not in query
        raise RequestCaptured()

    with WebPubSubChatServiceClient(ENDPOINT, HUB, AzureKeyCredential(ACCESS_KEY)) as client:
        with pytest.raises(RequestCaptured):
            list(getattr(client, operation_name)(*arguments, max_page_size=7, raw_request_hook=capture))


class FakeTokenCredential:
    def get_token(self, *_scopes, **_kwargs):
        return AccessToken("entra-token", int(time.time()) + 3600)


def _capture_list_roles_request(client):
    captured = {}

    def capture(pipeline_request):
        captured["request"] = pipeline_request.http_request
        raise RequestCaptured()

    with pytest.raises(RequestCaptured):
        list(client.list_roles(raw_request_hook=capture))
    return captured["request"]


@pytest.mark.parametrize(
    "endpoint,hub,credential",
    [
        (None, HUB, AzureKeyCredential(ACCESS_KEY)),
        ("", HUB, AzureKeyCredential(ACCESS_KEY)),
        (ENDPOINT, None, AzureKeyCredential(ACCESS_KEY)),
        (ENDPOINT, "", AzureKeyCredential(ACCESS_KEY)),
        (ENDPOINT, HUB, None),
    ],
)
def test_constructor_validation(endpoint, hub, credential):
    with pytest.raises(ValueError):
        WebPubSubChatServiceClient(endpoint=endpoint, hub=hub, credential=credential)


@pytest.mark.parametrize("conn_str", [None, ""])
def test_connection_string_validation(conn_str):
    with pytest.raises(ValueError):
        WebPubSubChatServiceClient.from_connection_string(conn_str=conn_str, hub=HUB)


def test_malformed_connection_string_does_not_expose_input():
    connection_string = f"Endpoint={ENDPOINT};AccessKey={ACCESS_KEY};malformed-secret-segment"

    with pytest.raises(ValueError) as error:
        WebPubSubChatServiceClient.from_connection_string(connection_string, HUB)

    assert str(error.value) == "Malformed connection string - expected 'key=value'"
    assert ACCESS_KEY not in str(error.value)
    assert "malformed-secret-segment" not in str(error.value)


def test_connection_string_parses_endpoint_access_key_and_port():
    client = WebPubSubChatServiceClient.from_connection_string(
        f"Endpoint={ENDPOINT};AccessKey={ACCESS_KEY};Port=8443;Version=1.0;",
        HUB,
    )
    try:
        assert client._config.endpoint == f"{ENDPOINT}:8443"
        assert client._config.credential.key == ACCESS_KEY
    finally:
        client.close()


def test_key_credential_request_uses_full_uri_audience_and_sixty_second_token():
    client = WebPubSubChatServiceClient(ENDPOINT, HUB, AzureKeyCredential(ACCESS_KEY))
    try:
        request = _capture_list_roles_request(client)
        token = request.headers["Authorization"].removeprefix("Bearer ")
        claims = jwt.decode(token, ACCESS_KEY, algorithms=["HS256"], audience=request.url)

        assert claims["aud"] == request.url
        assert "api-version=2026-11-01" in request.url
        assert 0 < claims["exp"] - int(time.time()) <= 60

    finally:
        client.close()


def test_updating_key_credential_changes_subsequent_request_tokens():
    credential = AzureKeyCredential(ACCESS_KEY)
    client = WebPubSubChatServiceClient(ENDPOINT, HUB, credential)
    try:
        first_request = _capture_list_roles_request(client)
        first_token = first_request.headers["Authorization"].removeprefix("Bearer ")

        updated_key = "updated-key-updated-key-updated-key-updated-key"
        credential.update(updated_key)
        second_request = _capture_list_roles_request(client)
        second_token = second_request.headers["Authorization"].removeprefix("Bearer ")

        assert first_token != second_token
        jwt.decode(first_token, ACCESS_KEY, algorithms=["HS256"], audience=first_request.url)
        jwt.decode(second_token, updated_key, algorithms=["HS256"], audience=second_request.url)
    finally:
        client.close()


@pytest.mark.parametrize("endpoint_suffix", ["", "/"])
@pytest.mark.parametrize("proxy_suffix", ["", "/"])
def test_reverse_proxy_preserves_path_query_and_original_key_audience(endpoint_suffix, proxy_suffix):
    proxy_endpoint = "https://proxy.contoso.com"
    with WebPubSubChatServiceClient(ENDPOINT, HUB, AzureKeyCredential(ACCESS_KEY)) as direct_client:
        original_url = _capture_list_roles_request(direct_client).url
    client = WebPubSubChatServiceClient(
        ENDPOINT + endpoint_suffix,
        HUB,
        AzureKeyCredential(ACCESS_KEY),
        reverse_proxy_endpoint=proxy_endpoint + proxy_suffix,
    )
    try:
        request = _capture_list_roles_request(client)
        assert request.url == original_url.replace(ENDPOINT, proxy_endpoint, 1)
        token = request.headers["Authorization"].removeprefix("Bearer ")
        claims = jwt.decode(token, ACCESS_KEY, algorithms=["HS256"], audience=original_url)

        assert urlparse(request.url).netloc == "proxy.contoso.com"
        assert urlparse(request.url).path == urlparse(original_url).path
        assert urlparse(request.url).query == urlparse(original_url).query
        assert claims["aud"] == original_url
    finally:
        client.close()


@pytest.mark.parametrize("endpoint_suffix", ["", "/"])
@pytest.mark.parametrize("proxy_suffix", ["", "/"])
def test_reverse_proxy_with_entra_credential_keeps_bearer_token(endpoint_suffix, proxy_suffix):
    proxy_endpoint = "https://proxy.contoso.com"
    with WebPubSubChatServiceClient(ENDPOINT, HUB, FakeTokenCredential()) as direct_client:
        original_url = _capture_list_roles_request(direct_client).url
    client = WebPubSubChatServiceClient(
        ENDPOINT + endpoint_suffix,
        HUB,
        FakeTokenCredential(),
        reverse_proxy_endpoint=proxy_endpoint + proxy_suffix,
    )
    try:
        request = _capture_list_roles_request(client)
        assert request.url == original_url.replace(ENDPOINT, proxy_endpoint, 1)
        assert urlparse(request.url).netloc == "proxy.contoso.com"
        assert request.headers["Authorization"] == "Bearer entra-token"
    finally:
        client.close()


def test_token_credential_client_access_token_uses_generated_operation():
    client = WebPubSubChatServiceClient(ENDPOINT, HUB, FakeTokenCredential())
    try:
        with patch.object(client, "_generate_client_token", return_value=Mock(token="token")) as generate:
            result = client.get_client_access_token(user_id="alice")

        base_url = f"wss://example.webpubsub.azure.com/client/hubs/{HUB}"
        assert result == {
            "baseUrl": base_url,
            "token": "token",
            "url": f"{base_url}?access_token=token",
        }
        generate.assert_called_once_with(user_id="alice", role=CHAT_ROLES, minutes_to_expire=60)
    finally:
        client.close()


def test_key_client_access_token_is_generated_locally():
    client = WebPubSubChatServiceClient(ENDPOINT, HUB, AzureKeyCredential(ACCESS_KEY))
    try:
        with patch.object(client, "_generate_client_token") as generate:
            result = client.get_client_access_token(user_id="alice")

        generate.assert_not_called()
        base_url = f"wss://example.webpubsub.azure.com/client/hubs/{HUB}"
        assert result["baseUrl"] == base_url
        assert result["url"] == f"{base_url}?access_token={result['token']}"
        claims = jwt.decode(
            result["token"],
            ACCESS_KEY,
            algorithms=["HS256"],
            audience=result["baseUrl"].replace("wss://", "https://"),
        )
        assert claims["sub"] == "alice"
        assert claims["role"] == CHAT_ROLES
        assert 3595 <= claims["exp"] - claims["iat"] <= 3605
    finally:
        client.close()


@pytest.mark.parametrize("credential", [AzureKeyCredential(ACCESS_KEY), FakeTokenCredential()])
@pytest.mark.parametrize("minutes_to_expire", [0, -1])
def test_client_access_token_rejects_invalid_expiration(credential, minutes_to_expire):
    client = WebPubSubChatServiceClient(ENDPOINT, HUB, credential)
    try:
        with patch.object(client, "_generate_client_token") as generate:
            with pytest.raises(ValueError, match="minutes_to_expire must be at least 1"):
                client.get_client_access_token(minutes_to_expire=minutes_to_expire)
        generate.assert_not_called()
    finally:
        client.close()


@pytest.mark.parametrize("endpoint", ["example.com", "ftp://example.com"])
@pytest.mark.parametrize("use_key", [True, False])
def test_client_access_token_rejects_unsupported_endpoint(endpoint, use_key):
    credential = AzureKeyCredential(ACCESS_KEY) if use_key else FakeTokenCredential()
    with WebPubSubChatServiceClient(endpoint, HUB, credential) as client:
        with patch.object(client, "_generate_client_token", return_value=Mock(token="token")) as generate:
            with pytest.raises(ValueError, match="HTTP or HTTPS"):
                client.get_client_access_token()
        generate.assert_not_called()


# Keep the capsys name: pytest uses it to inject the fixture that captures stdout and stderr.
def test_client_access_sample_does_not_log_token(monkeypatch, capsys):
    monkeypatch.setenv("WPS_CHAT_CONNECTION_STRING", f"Endpoint={ENDPOINT};AccessKey={ACCESS_KEY}")
    base_url = f"wss://example.webpubsub.azure.com/client/hubs/{HUB}"
    access = {"baseUrl": base_url, "token": "secret-token", "url": f"{base_url}?access_token=secret-token"}
    sample_path = Path(__file__).resolve().parents[1] / "samples" / "sample_client_access.py"

    with patch.object(WebPubSubChatServiceClient, "get_client_access_token", return_value=access):
        runpy.run_path(str(sample_path), run_name="__main__")

    captured = capsys.readouterr()
    assert captured.out == f"{base_url}\n"
    assert captured.err == ""


@pytest.mark.parametrize(
    "sample_name,variable",
    [
        ("sample_errors.py", "WPS_CHAT_CONNECTION_STRING"),
        ("sample_logging.py", "WPS_CHAT_ENDPOINT"),
        ("sample_roles_and_permissions.py", "WPS_CHAT_CONNECTION_STRING"),
        ("sample_roles_and_permissions_async.py", "WPS_CHAT_CONNECTION_STRING"),
    ],
)
def test_sample_without_configuration_exits_successfully(sample_name, variable, monkeypatch):
    monkeypatch.delenv(variable, raising=False)
    sample_path = Path(__file__).resolve().parents[1] / "samples" / sample_name

    result = subprocess.run(
        [sys.executable, str(sample_path)],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout == f"Set {variable} to run this sample.\n"
    assert result.stderr == ""


def test_builtin_roles_and_generated_permissions():
    assert BuiltInChatRoles.USER_NORMAL == "user.normal"
    assert BuiltInChatRoles.ROOM_MEMBER == "room.member"
    assert BuiltInChatRoles.ROOM_OPERATOR == "room.operator"
    assert ChatPermission.USER_CREATE_ROOM == "user.create_room"
    assert ChatPermission.USER_FETCH_ALL_ROOMS == "user.fetch_all_rooms"
    assert ChatPermission.ROOM_INVITE == "room.invite"
    assert ChatPermission.ROOM_REMOVE_USER == "room.remove_user"
    assert ChatPermission.ROOM_HISTORY == "room.history"
    assert ChatPermission.ROOM_PUBLISH_MESSAGE == "room.publish_message"


@pytest.mark.parametrize("dot_segment", [".", "..", "%2e", "%2E", "%2e%2e", ".%2e", "%2e.", "%252e", "%252e%252e"])
def test_hub_rejects_dot_path_segments(dot_segment):
    with pytest.raises(ValueError, match="must not be '\\.' or '\\.\\.'"):
        WebPubSubChatServiceClient(ENDPOINT, dot_segment, AzureKeyCredential(ACCESS_KEY))


@pytest.mark.parametrize("dot_segment", [".", "..", "%2e", "%2E", "%2e%2e", ".%2e", "%2e.", "%252e", "%252e%252e"])
@pytest.mark.parametrize(
    "invoke",
    [
        lambda client, seg: client.create_or_replace_role(seg, ChatRoleCreateOrReplace(permissions=[])),
        lambda client, seg: client.get_role(seg),
        lambda client, seg: client.delete_role(seg),
        lambda client, seg: client.create_or_replace_room(seg, ChatRoomCreateOrReplace(title="Room")),
        lambda client, seg: client.get_room(seg),
        lambda client, seg: client.delete_room(seg),
        lambda client, seg: list(client.list_room_members(seg)),
        lambda client, seg: client.create_or_replace_room_member(
            seg, "alice", ChatRoomMemberCreateOrReplace(role_name="room.member")
        ),
        lambda client, seg: client.create_or_replace_room_member(
            "general", seg, ChatRoomMemberCreateOrReplace(role_name="room.member")
        ),
        lambda client, seg: client.delete_room_member(seg, "alice"),
        lambda client, seg: client.delete_room_member("general", seg),
        lambda client, seg: list(client.list_topics(seg)),
        lambda client, seg: client.create_or_replace_topic(seg, "topic", ChatTopicCreateOrReplace(title="Topic")),
        lambda client, seg: client.create_or_replace_topic("general", seg, ChatTopicCreateOrReplace(title="Topic")),
        lambda client, seg: client.get_topic(seg, "topic"),
        lambda client, seg: client.get_topic("general", seg),
        lambda client, seg: client.update_topic(seg, "topic", ChatTopicUpdate(title="Topic")),
        lambda client, seg: client.update_topic("general", seg, ChatTopicUpdate(title="Topic")),
        lambda client, seg: client.delete_topic(seg, "topic"),
        lambda client, seg: client.delete_topic("general", seg),
        lambda client, seg: client.get_conversation(seg),
        lambda client, seg: list(client.list_messages(seg)),
        lambda client, seg: client.update_message(
            seg, "m1", ChatMessageUpdate(content=MessageContent(text="Updated"))
        ),
        lambda client, seg: client.update_message(
            "c.general.default", seg, ChatMessageUpdate(content=MessageContent(text="Updated"))
        ),

        lambda client, seg: client.delete_message(seg, "m1"),
        lambda client, seg: client.delete_message("c.general.default", seg),
        lambda client, seg: client.create_or_replace_user(
            seg, HumanChatUserCreateOrReplace(nickname="Alice", role_name="user.normal")
        ),
        lambda client, seg: client.get_user(seg),
        lambda client, seg: client.delete_user(seg),
        lambda client, seg: list(client.list_rooms_for_user(seg)),
    ],
)
def test_operations_reject_dot_path_segments_before_sending(dot_segment, invoke):
    with WebPubSubChatServiceClient(ENDPOINT, HUB, AzureKeyCredential(ACCESS_KEY)) as client:
        with patch.object(client._client._pipeline._transport, "send") as send:
            with pytest.raises(ValueError, match="must not be '\\.' or '\\.\\.'"):
                invoke(client, dot_segment)
            send.assert_not_called()


@pytest.mark.parametrize(
    "valid_segment",
    ["...", "alice.smith", "c.room.default", "room.reader", ".leading", "trailing.", "part%2e-name", "%2e%2e%2e"],
)
def test_operations_allow_valid_segments_containing_dots(valid_segment):
    def capture(_pipeline_request):
        raise RequestCaptured()

    with WebPubSubChatServiceClient(ENDPOINT, HUB, AzureKeyCredential(ACCESS_KEY)) as client:
        with pytest.raises(RequestCaptured):
            client.get_user(valid_segment, raw_request_hook=capture)


def test_custom_per_call_policies_and_send_request_path_validation():
    called = []

    class CustomPolicy(SansIOHTTPPolicy):
        def on_request(self, request):
            called.append(request.http_request.url)

    with WebPubSubChatServiceClient(
        ENDPOINT, HUB, AzureKeyCredential(ACCESS_KEY), per_call_policies=[CustomPolicy()]
    ) as client:
        with patch.object(client._client._pipeline._transport, "send") as send:
            with pytest.raises(ValueError, match="must not be '\\.' or '\\.\\.'"):
                client.send_request(HttpRequest("GET", "/chat/api/hubs/chat/users/%2e%2e"))
            send.assert_not_called()

        def capture(_pipeline_request):
            raise RequestCaptured()

        with pytest.raises(RequestCaptured):
            client.get_user("alice", raw_request_hook=capture)
        assert len(called) == 1

