# coding: utf-8
# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
from urllib.parse import urlparse

import pytest
from azure.core.credentials import AzureKeyCredential
from azure.messaging.webpubsubservice.aio import WebPubSubServiceClient

ENDPOINT = "https://host.webpubsub.azure.com"
HUB = "hub"
ACCESS_KEY = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789ABCDEFGH"


async def _collect(pager):
    return [item async for item in pager]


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
    (lambda c, v, **kw: c.remove_user_from_group(v, "u", **kw), "/api/hubs/hub/users/u/groups/{v}"),
    (lambda c, v, **kw: c.group_exists(v, **kw), "/api/hubs/hub/groups/{v}"),
    (lambda c, v, **kw: c.close_group_connections(v, **kw), "/api/hubs/hub/groups/{v}/:closeConnections"),
    (lambda c, v, **kw: _collect(c.list_connections(group=v, **kw)), "/api/hubs/hub/groups/{v}/connections"),
    (lambda c, v, **kw: c.add_connection_to_group("g", v, **kw), "/api/hubs/hub/groups/g/connections/{v}"),
    (lambda c, v, **kw: c.remove_connection_from_group(v, "c", **kw), "/api/hubs/hub/groups/{v}/connections/c"),
    (lambda c, v, **kw: c.close_connection(v, **kw), "/api/hubs/hub/connections/{v}"),
    (lambda c, v, **kw: c.connection_exists(v, **kw), "/api/hubs/hub/connections/{v}"),
    (lambda c, v, **kw: c.remove_connection_from_all_groups(v, **kw), "/api/hubs/hub/connections/{v}/groups"),
    (
        lambda c, v, **kw: c.grant_permission("sendToGroup", v, **kw),
        "/api/hubs/hub/permissions/sendToGroup/connections/{v}",
    ),
    (
        lambda c, v, **kw: c.has_permission("sendToGroup", v, **kw),
        "/api/hubs/hub/permissions/sendToGroup/connections/{v}",
    ),
]


class _RequestCaptured(Exception):
    pass


def _hook_into(sent):
    def _hook(pipeline_request):
        sent.append(pipeline_request.http_request.url)
        raise _RequestCaptured()

    return _hook


@pytest.mark.asyncio
@pytest.mark.parametrize("operation,_path", OPERATIONS)
@pytest.mark.parametrize("value", [".", ".."])
async def test_dot_segment_path_parameter_is_rejected_before_sending_async(operation, _path, value):
    sent = []
    async with WebPubSubServiceClient(ENDPOINT, HUB, AzureKeyCredential(ACCESS_KEY)) as client:
        with pytest.raises(ValueError, match="cannot be '.' or '..'"):
            await operation(client, value, raw_request_hook=_hook_into(sent))
    assert sent == []


@pytest.mark.asyncio
@pytest.mark.parametrize("operation,path", OPERATIONS)
@pytest.mark.parametrize("value,encoded", [("u1", "u1"), ("...", "..."), ("a/../..", "a%2F..%2F..")])
async def test_path_parameter_is_encoded_as_single_segment_async(operation, path, value, encoded):
    sent = []
    async with WebPubSubServiceClient(ENDPOINT, HUB, AzureKeyCredential(ACCESS_KEY)) as client:
        with pytest.raises(_RequestCaptured):
            await operation(client, value, raw_request_hook=_hook_into(sent))
    assert len(sent) == 1
    assert urlparse(sent[0]).path == path.format(v=encoded)


class _FakeAsyncTokenCredential:
    async def get_token(self, *scopes, **kwargs):
        raise AssertionError("A token should not be requested.")

    async def close(self):
        pass


@pytest.mark.asyncio
@pytest.mark.parametrize("use_key", [True, False])
@pytest.mark.parametrize("client_protocol", ["Default", "MQTT", "SocketIO"])
@pytest.mark.parametrize("hub", [".", ".."])
async def test_dot_segment_hub_is_rejected_by_get_client_access_token_async(use_key, client_protocol, hub):
    credential = AzureKeyCredential(ACCESS_KEY) if use_key else _FakeAsyncTokenCredential()
    sent = []
    async with WebPubSubServiceClient(ENDPOINT, hub, credential) as client:
        with pytest.raises(ValueError, match="cannot be '.' or '..'"):
            await client.get_client_access_token(client_protocol=client_protocol, raw_request_hook=_hook_into(sent))
    assert sent == []


@pytest.mark.asyncio
async def test_get_client_access_token_url_unchanged_for_valid_hub_async():
    async with WebPubSubServiceClient(ENDPOINT, "my.hub", AzureKeyCredential(ACCESS_KEY)) as client:
        token = await client.get_client_access_token()
    assert token["baseUrl"] == "wss://host.webpubsub.azure.com/client/hubs/my.hub"
    assert token["url"] == "{}?access_token={}".format(token["baseUrl"], token["token"])
