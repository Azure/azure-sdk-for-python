# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
"""Offline tests for sending base model information when registering a model."""

import asyncio
import json
from typing import Any
from unittest import mock

import pytest
from azure.core.credentials import AccessToken
from azure.core.pipeline.transport import AsyncHttpTransport, HttpTransport

from azure.ai.projects import AIProjectClient
from azure.ai.projects.aio import AIProjectClient as AsyncAIProjectClient
from azure.ai.projects.models import ModelVersion

BASE_MODEL = "azureml://registries/azure-huggingface/models/example-base-model/versions/5"
ENDPOINT = "https://example.services.ai.azure.com/api/projects/project"


class CapturedRequest(Exception):
    """Stop the request after capturing its body."""


class FakeCredential:  # pylint: disable=too-few-public-methods
    """Synchronous and asynchronous credential for offline tests."""

    def get_token(self, *scopes: str, **kwargs: Any) -> AccessToken:  # pylint: disable=unused-argument
        return AccessToken("fake", 4102444800)


class AsyncFakeCredential:  # pylint: disable=too-few-public-methods
    """Asynchronous credential for offline tests."""

    async def get_token(self, *scopes: str, **kwargs: Any) -> AccessToken:  # pylint: disable=unused-argument
        return AccessToken("fake", 4102444800)


class CapturingTransport(HttpTransport):
    """Capture the model registration request."""

    def __init__(self) -> None:
        self.body: Any = None

    def capture(self, request: Any) -> None:
        self.body = json.loads(request.body)
        raise CapturedRequest()

    def send(self, request: Any, **kwargs: Any) -> Any:  # type: ignore[override]
        self.capture(request)

    def open(self) -> None:
        pass

    def close(self) -> None:
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args: Any) -> None:
        pass


class CapturingAsyncTransport(AsyncHttpTransport):
    """Capture the asynchronous model registration request."""

    def __init__(self) -> None:
        self.body: Any = None

    async def send(self, request: Any, **kwargs: Any) -> Any:  # type: ignore[override]  # pylint: disable=unused-argument
        self.body = json.loads(request.body)
        raise CapturedRequest()

    async def open(self) -> None:
        pass

    async def close(self) -> None:
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args: Any) -> None:
        pass


PENDING = {
    "blobReferenceForConsumption": {
        "blobUri": "https://acct.blob.core.windows.net/c/path",
        "credential": {"sasUri": "https://acct.blob.core.windows.net/c/path?sig=abc"},
    },
    "temporaryDataReferenceId": "pending-id",
}


def _underlying(ops: Any) -> Any:
    return getattr(ops, "_operation", ops)


@pytest.mark.parametrize("use_async", [False, True])
@pytest.mark.parametrize("base_model", [BASE_MODEL, None])
def test_create_sends_base_model(tmp_path, use_async, base_model):
    (tmp_path / "weights.bin").write_bytes(b"x")
    tags = {"owner": "test"}
    kwargs = {
        "name": "my-model",
        "version": "1",
        "source": tmp_path,
        "weight_type": "FullWeight",
        "base_model": base_model,
        "tags": tags,
        "wait_for_commit": False,
    }
    if use_async:
        transport: Any = CapturingAsyncTransport()

        async def run():
            async with AsyncAIProjectClient(
                ENDPOINT, AsyncFakeCredential(), transport=transport, allow_preview=True  # type: ignore[arg-type]
            ) as client:
                ops = client.beta.models
                inner = _underlying(ops)
                with mock.patch.object(
                    inner, "pending_upload", new=mock.AsyncMock(return_value=PENDING)
                ), mock.patch.object(inner, "_upload_with_container_client", new=mock.AsyncMock()):
                    await inner.create(**kwargs)

        with pytest.raises(CapturedRequest):
            asyncio.run(run())
    else:
        transport = CapturingTransport()
        with AIProjectClient(ENDPOINT, FakeCredential(), transport=transport, allow_preview=True) as client:
            inner = _underlying(client.beta.models)
            with mock.patch.object(inner, "pending_upload", return_value=PENDING), mock.patch.object(
                type(inner), "_run_azcopy", staticmethod(lambda *args, **kw: None)
            ), mock.patch.object(type(inner), "_resolve_azcopy", staticmethod(lambda *args, **kw: "azcopy")):
                with pytest.raises(CapturedRequest):
                    inner.create(**kwargs)

    expected: dict[str, Any] = {
        "blobUri": "https://acct.blob.core.windows.net/c/path",
        "weightType": "FullWeight",
        "tags": {"owner": "test"},
    }
    if base_model:
        expected["baseModel"] = base_model
        expected["derivedModelInformation"] = {"baseModel": base_model}
    assert transport.body == expected
    assert tags == {"owner": "test"}


@pytest.mark.parametrize("use_async", [False, True])
@pytest.mark.parametrize("as_dict", [False, True])
def test_pending_create_version_sends_base_model(use_async, as_dict):
    payload = {"blobUri": "https://acct.blob.core.windows.net/c/path", "baseModel": BASE_MODEL}
    body: Any = dict(payload) if as_dict else ModelVersion({**payload, "id": "read-only-id", "name": "my-model"})

    if use_async:
        transport: Any = CapturingAsyncTransport()

        async def run():
            async with AsyncAIProjectClient(
                ENDPOINT, AsyncFakeCredential(), transport=transport, allow_preview=True  # type: ignore[arg-type]
            ) as client:
                await client.beta.models.pending_create_version("my-model", "1", body)

        with pytest.raises(CapturedRequest):
            asyncio.run(run())
    else:
        transport = CapturingTransport()
        with AIProjectClient(ENDPOINT, FakeCredential(), transport=transport, allow_preview=True) as client:
            with pytest.raises(CapturedRequest):
                client.beta.models.pending_create_version("my-model", "1", body)

    assert transport.body == {**payload, "derivedModelInformation": {"baseModel": BASE_MODEL}}
    assert "derivedModelInformation" not in body


@pytest.mark.parametrize("use_async", [False, True])
@pytest.mark.parametrize("derived", [{"baseModel": BASE_MODEL}, None])
def test_pending_create_version_preserves_explicit_derived_information(use_async, derived):
    payload = {
        "blobUri": "https://acct.blob.core.windows.net/c/path",
        "baseModel": "other",
        "derivedModelInformation": derived,
    }
    if use_async:
        transport: Any = CapturingAsyncTransport()

        async def run():
            async with AsyncAIProjectClient(
                ENDPOINT, AsyncFakeCredential(), transport=transport, allow_preview=True  # type: ignore[arg-type]
            ) as client:
                await client.beta.models.pending_create_version("my-model", "1", dict(payload))

        with pytest.raises(CapturedRequest):
            asyncio.run(run())
    else:
        transport = CapturingTransport()
        with AIProjectClient(ENDPOINT, FakeCredential(), transport=transport, allow_preview=True) as client:
            with pytest.raises(CapturedRequest):
                client.beta.models.pending_create_version("my-model", "1", dict(payload))
    assert transport.body == payload
