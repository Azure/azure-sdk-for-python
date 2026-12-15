# pylint: disable=line-too-long,useless-suppression
# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
"""Tests the Foundry-Features header on the connection authorization methods of the async `.agents` sub-client.

The connection authorization methods always send `Foundry-Features: ConnectionAuthorizations=V1Preview`
(regardless of `allow_preview`), merged with any caller-supplied Foundry-Features value.
"""

from typing import Any

import pytest
from azure.core.pipeline.transport import AsyncHttpTransport
from azure.ai.projects.aio import AIProjectClient as AsyncAIProjectClient

from foundry_features_header_test_base import (
    FAKE_ENDPOINT,
    FOUNDRY_FEATURES_HEADER,
    AsyncFakeCredential,
    _RequestCaptured,
)

CONNECTION_AUTHORIZATIONS_HEADER_VALUE = "ConnectionAuthorizations=V1Preview"

CONNECTION_AUTHORIZATION_METHODS = ["get_authorization", "grant_authorization", "revoke_authorization"]


class CapturingAsyncTransport(AsyncHttpTransport):
    """Async transport that captures the outgoing request and raises _RequestCaptured."""

    async def send(self, request: Any, **kwargs: Any) -> Any:  # type: ignore[override]
        raise _RequestCaptured(request)

    async def open(self) -> None:
        pass

    async def close(self) -> None:
        pass

    async def __aenter__(self) -> "CapturingAsyncTransport":
        return self

    async def __aexit__(self, *args: Any) -> None:
        pass


def _make_client(allow_preview: bool) -> AsyncAIProjectClient:
    return AsyncAIProjectClient(
        endpoint=FAKE_ENDPOINT,
        credential=AsyncFakeCredential(),  # type: ignore[arg-type]
        allow_preview=allow_preview,
        transport=CapturingAsyncTransport(),
    )


async def _capture_async(client: AsyncAIProjectClient, method_name: str, **kwargs: Any) -> Any:
    method = getattr(client.agents, method_name)
    try:
        await method("agent-test", "connection-test", **kwargs)
    except _RequestCaptured as exc:
        return exc.request
    raise AssertionError("Transport was never called")


class TestFoundryFeaturesHeaderOnConnectionAuthorizationsAsync:

    @pytest.mark.asyncio
    @pytest.mark.parametrize("allow_preview", [False, True])
    @pytest.mark.parametrize("method_name", CONNECTION_AUTHORIZATION_METHODS)
    async def test_header_sent_on_connection_authorization_methods_async(
        self, method_name: str, allow_preview: bool
    ) -> None:
        async with _make_client(allow_preview) as client:
            request = await _capture_async(client, method_name)
        assert request.headers.get(FOUNDRY_FEATURES_HEADER) == CONNECTION_AUTHORIZATIONS_HEADER_VALUE

    @pytest.mark.asyncio
    @pytest.mark.parametrize("method_name", CONNECTION_AUTHORIZATION_METHODS)
    async def test_header_merged_with_caller_supplied_value_async(self, method_name: str) -> None:
        headers = {FOUNDRY_FEATURES_HEADER: "Custom=V1Preview", "SomeOtherHeaderName": "SomeOtherHeaderValue"}
        async with _make_client(allow_preview=False) as client:
            request = await _capture_async(client, method_name, headers=headers)
        assert (
            request.headers.get(FOUNDRY_FEATURES_HEADER) == f"Custom=V1Preview,{CONNECTION_AUTHORIZATIONS_HEADER_VALUE}"
        )
        assert request.headers.get("SomeOtherHeaderName") == "SomeOtherHeaderValue"
        # The caller's dictionary is not mutated.
        assert headers[FOUNDRY_FEATURES_HEADER] == "Custom=V1Preview"
