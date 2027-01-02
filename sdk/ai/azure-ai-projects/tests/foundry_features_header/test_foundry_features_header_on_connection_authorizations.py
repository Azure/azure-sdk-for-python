# pylint: disable=line-too-long,useless-suppression
# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
"""Tests the Foundry-Features header on the connection authorization methods of the sync `.agents` sub-client.

The connection authorization methods always send `Foundry-Features: ConnectionAuthorizations=V1Preview`
(regardless of `allow_preview`), merged with any caller-supplied Foundry-Features value.
"""

from typing import Any

import pytest
from azure.core.pipeline.transport import HttpTransport
from azure.ai.projects import AIProjectClient

from foundry_features_header_test_base import (
    FAKE_ENDPOINT,
    FOUNDRY_FEATURES_HEADER,
    FakeCredential,
    _RequestCaptured,
)

CONNECTION_AUTHORIZATIONS_HEADER_VALUE = "ConnectionAuthorizations=V1Preview"

CONNECTION_AUTHORIZATION_METHODS = ["get_authorization", "grant_authorization", "revoke_authorization"]


class CapturingTransport(HttpTransport):
    """Sync transport that captures the outgoing request and raises _RequestCaptured."""

    def send(self, request: Any, **kwargs: Any) -> Any:  # type: ignore[override]
        raise _RequestCaptured(request)

    def open(self) -> None:
        pass

    def close(self) -> None:
        pass

    def __enter__(self) -> "CapturingTransport":
        return self

    def __exit__(self, *args: Any) -> None:
        pass


def _make_client(allow_preview: bool) -> AIProjectClient:
    return AIProjectClient(
        endpoint=FAKE_ENDPOINT,
        credential=FakeCredential(),  # type: ignore[arg-type]
        allow_preview=allow_preview,
        transport=CapturingTransport(),
    )


def _capture(client: AIProjectClient, method_name: str, **kwargs: Any) -> Any:
    method = getattr(client.agents, method_name)
    try:
        method("agent-test", "connection-test", **kwargs)
    except _RequestCaptured as exc:
        return exc.request
    raise AssertionError("Transport was never called")


class TestFoundryFeaturesHeaderOnConnectionAuthorizations:

    @pytest.mark.parametrize("allow_preview", [False, True])
    @pytest.mark.parametrize("method_name", CONNECTION_AUTHORIZATION_METHODS)
    def test_header_sent_on_connection_authorization_methods(self, method_name: str, allow_preview: bool) -> None:
        with _make_client(allow_preview) as client:
            request = _capture(client, method_name)
        assert request.headers.get(FOUNDRY_FEATURES_HEADER) == CONNECTION_AUTHORIZATIONS_HEADER_VALUE

    @pytest.mark.parametrize("method_name", CONNECTION_AUTHORIZATION_METHODS)
    def test_header_merged_with_caller_supplied_value(self, method_name: str) -> None:
        headers = {FOUNDRY_FEATURES_HEADER: "Custom=V1Preview", "SomeOtherHeaderName": "SomeOtherHeaderValue"}
        with _make_client(allow_preview=False) as client:
            request = _capture(client, method_name, headers=headers)
        assert (
            request.headers.get(FOUNDRY_FEATURES_HEADER) == f"Custom=V1Preview,{CONNECTION_AUTHORIZATIONS_HEADER_VALUE}"
        )
        assert request.headers.get("SomeOtherHeaderName") == "SomeOtherHeaderValue"
        # The caller's dictionary is not mutated.
        assert headers[FOUNDRY_FEATURES_HEADER] == "Custom=V1Preview"
