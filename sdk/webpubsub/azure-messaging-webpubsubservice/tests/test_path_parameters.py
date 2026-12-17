# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
from unittest.mock import Mock, AsyncMock
from urllib.parse import quote, urlsplit

import pytest
from azure.core.credentials import AzureKeyCredential
from azure.messaging.webpubsubservice import WebPubSubServiceClient
from azure.messaging.webpubsubservice.aio import WebPubSubServiceClient as AsyncWebPubSubServiceClient

OPERATIONS = [
    ("send_to_user", {"user_id": None, "message": "message"}),
    ("close_user_connections", {"user_id": None}),
    ("add_user_to_group", {"group": "group", "user_id": None}),
    ("remove_user_from_group", {"group": "group", "user_id": None}),
    ("add_user_to_group", {"group": None, "user_id": "user"}),
    ("send_to_group", {"group": None, "message": "message"}),
    ("close_connection", {"connection_id": None}),
    ("grant_permission", {"permission": None, "connection_id": "connection"}),
]


@pytest.mark.parametrize("value", [".", ".."])
@pytest.mark.parametrize("operation,arguments", OPERATIONS)
def test_rejects_dot_segments(value, operation, arguments):
    transport = Mock()
    transport.send.side_effect = AssertionError("A request was sent.")
    client = WebPubSubServiceClient(
        "https://example.test",
        "hub",
        AzureKeyCredential("local-test-key-for-path-parameters-only"),
        transport=transport,
    )
    arguments = {name: value if argument is None else argument for name, argument in arguments.items()}

    with pytest.raises(ValueError, match="Path parameters cannot be"):
        getattr(client, operation)(**arguments)

    transport.send.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("value", [".", ".."])
@pytest.mark.parametrize("operation,arguments", OPERATIONS)
async def test_rejects_dot_segments_async(value, operation, arguments):
    transport = AsyncMock()
    transport.send.side_effect = AssertionError("A request was sent.")
    client = AsyncWebPubSubServiceClient(
        "https://example.test",
        "hub",
        AzureKeyCredential("local-test-key-for-path-parameters-only"),
        transport=transport,
        reverse_proxy_endpoint="https://proxy.test",
    )
    arguments = {name: value if argument is None else argument for name, argument in arguments.items()}

    with pytest.raises(ValueError, match="Path parameters cannot be"):
        await getattr(client, operation)(**arguments)

    transport.send.assert_not_called()


@pytest.mark.parametrize("value", [".", ".."])
def test_rejects_hub_dot_segments(value):
    transport = Mock()
    transport.send.side_effect = AssertionError("A request was sent.")
    with pytest.raises(ValueError, match="Path parameters cannot be"):
        WebPubSubServiceClient(
            "https://example.test",
            value,
            AzureKeyCredential("local-test-key-for-path-parameters-only"),
            transport=transport,
        )
    transport.send.assert_not_called()


class RequestCaptured(Exception):
    pass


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
