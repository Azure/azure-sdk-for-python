# coding: utf-8
# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
from urllib.parse import urlparse

import pytest
from azure.core.credentials import AzureKeyCredential
from azure.messaging.webpubsubservice import WebPubSubServiceClient

ENDPOINT = "https://host.webpubsub.azure.com"
HUB = "hub"
ACCESS_KEY = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789ABCDEFGH"

# (operation, expected path template). "{v}" is the encoded value under test.
OPERATIONS = [
    (lambda c, v, **kw: c.send_to_user(v, "m", content_type="text/plain", **kw), "/api/hubs/hub/users/{v}/:send"),
    (lambda c, v, **kw: c.send_to_group(v, "m", content_type="text/plain", **kw), "/api/hubs/hub/groups/{v}/:send"),
    (
        lambda c, v, **kw: c.send_to_connection(v, "m", content_type="text/plain", **kw),
        "/api/hubs/hub/connections/{v}/:send",
    ),
    (lambda c, v, **kw: c.user_exists(v, **kw), "/api/hubs/hub/users/{v}"),
    (lambda c, v, **kw: c.close_user_connections(v, **kw), "/api/hubs/hub/users/{v}/:closeConnections"),
    (lambda c, v, **kw: c.remove_user_from_all_groups(v, **kw), "/api/hubs/hub/users/{v}/groups"),
    (lambda c, v, **kw: c.add_user_to_group("g", v, **kw), "/api/hubs/hub/users/{v}/groups/g"),
    (lambda c, v, **kw: c.add_user_to_group(v, "u", **kw), "/api/hubs/hub/users/u/groups/{v}"),
    (lambda c, v, **kw: c.remove_user_from_group("g", v, **kw), "/api/hubs/hub/users/{v}/groups/g"),
    (lambda c, v, **kw: c.remove_user_from_group(v, "u", **kw), "/api/hubs/hub/users/u/groups/{v}"),
    (lambda c, v, **kw: c.group_exists(v, **kw), "/api/hubs/hub/groups/{v}"),
    (lambda c, v, **kw: c.close_group_connections(v, **kw), "/api/hubs/hub/groups/{v}/:closeConnections"),
    (lambda c, v, **kw: list(c.list_connections(group=v, **kw)), "/api/hubs/hub/groups/{v}/connections"),
    (lambda c, v, **kw: list(c.list_connections_in_group(v, **kw)), "/api/hubs/hub/groups/{v}/connections"),
    (lambda c, v, **kw: c.add_connection_to_group(v, "c", **kw), "/api/hubs/hub/groups/{v}/connections/c"),
    (lambda c, v, **kw: c.add_connection_to_group("g", v, **kw), "/api/hubs/hub/groups/g/connections/{v}"),
    (lambda c, v, **kw: c.remove_connection_from_group(v, "c", **kw), "/api/hubs/hub/groups/{v}/connections/c"),
    (lambda c, v, **kw: c.remove_connection_from_group("g", v, **kw), "/api/hubs/hub/groups/g/connections/{v}"),
    (lambda c, v, **kw: c.close_connection(v, **kw), "/api/hubs/hub/connections/{v}"),
    (lambda c, v, **kw: c.connection_exists(v, **kw), "/api/hubs/hub/connections/{v}"),
    (lambda c, v, **kw: c.remove_connection_from_all_groups(v, **kw), "/api/hubs/hub/connections/{v}/groups"),
    (
        lambda c, v, **kw: c.grant_permission("sendToGroup", v, **kw),
        "/api/hubs/hub/permissions/sendToGroup/connections/{v}",
    ),
    (
        lambda c, v, **kw: c.revoke_permission("sendToGroup", v, **kw),
        "/api/hubs/hub/permissions/sendToGroup/connections/{v}",
    ),
    (
        lambda c, v, **kw: c.check_permission("sendToGroup", v, **kw),
        "/api/hubs/hub/permissions/sendToGroup/connections/{v}",
    ),
    (
        lambda c, v, **kw: c.has_permission("sendToGroup", v, **kw),
        "/api/hubs/hub/permissions/sendToGroup/connections/{v}",
    ),
    (lambda c, v, **kw: c.check_permission(v, "c", **kw), "/api/hubs/hub/permissions/{v}/connections/c"),
]


class _RequestCaptured(Exception):
    pass


def _create_client(hub=HUB):
    return WebPubSubServiceClient(ENDPOINT, hub, AzureKeyCredential(ACCESS_KEY))


def _capture_path(operation, client, value):
    sent = []

    def _hook(pipeline_request):
        sent.append(pipeline_request.http_request.url)
        raise _RequestCaptured()

    with pytest.raises(_RequestCaptured):
        operation(client, value, raw_request_hook=_hook)
    assert len(sent) == 1
    return urlparse(sent[0]).path


@pytest.mark.parametrize("operation,_path", OPERATIONS)
@pytest.mark.parametrize("value", [".", ".."])
def test_dot_segment_path_parameter_is_rejected_before_sending(operation, _path, value):
    client = _create_client()
    sent = []

    def _hook(pipeline_request):
        sent.append(pipeline_request.http_request.url)
        raise _RequestCaptured()

    with pytest.raises(ValueError, match="cannot be '.' or '..'"):
        operation(client, value, raw_request_hook=_hook)
    assert sent == []


@pytest.mark.parametrize("operation,path", OPERATIONS)
@pytest.mark.parametrize(
    "value,encoded",
    [
        ("u1", "u1"),
        ("...", "..."),
        (".a", ".a"),
        ("a..", "a.."),
        ("a/../..", "a%2F..%2F.."),
        ("../", "..%2F"),
        ("%2E%2E", "%252E%252E"),
        ("a b?#", "a%20b%3F%23"),
    ],
)
def test_path_parameter_is_encoded_as_single_segment(operation, path, value, encoded):
    client = _create_client()
    assert _capture_path(operation, client, value) == path.format(v=encoded)


@pytest.mark.parametrize("hub", [".", ".."])
def test_dot_segment_hub_is_rejected_before_sending(hub):
    client = _create_client(hub=hub)
    sent = []

    def _hook(pipeline_request):
        sent.append(pipeline_request.http_request.url)
        raise _RequestCaptured()

    with pytest.raises(ValueError, match="cannot be '.' or '..'"):
        client.close_all_connections(raw_request_hook=_hook)
    with pytest.raises(ValueError, match="cannot be '.' or '..'"):
        client.send_to_all("m", content_type="text/plain", raw_request_hook=_hook)
    assert sent == []


class _FakeTokenCredential:
    def get_token(self, *scopes, **kwargs):
        raise AssertionError("A token should not be requested.")


@pytest.mark.parametrize("credential", [AzureKeyCredential(ACCESS_KEY), _FakeTokenCredential()])
@pytest.mark.parametrize("client_protocol", ["Default", "MQTT", "SocketIO"])
@pytest.mark.parametrize("hub", [".", ".."])
def test_dot_segment_hub_is_rejected_by_get_client_access_token(credential, client_protocol, hub):
    client = WebPubSubServiceClient(ENDPOINT, hub, credential)
    sent = []

    def _hook(pipeline_request):
        sent.append(pipeline_request.http_request.url)
        raise _RequestCaptured()

    with pytest.raises(ValueError, match="cannot be '.' or '..'"):
        client.get_client_access_token(client_protocol=client_protocol, raw_request_hook=_hook)
    assert sent == []


def test_get_client_access_token_url_unchanged_for_valid_hub():
    client = _create_client(hub="my.hub")
    token = client.get_client_access_token()
    assert token["baseUrl"] == "wss://host.webpubsub.azure.com/client/hubs/my.hub"
    assert token["url"] == "{}?access_token={}".format(token["baseUrl"], token["token"])
