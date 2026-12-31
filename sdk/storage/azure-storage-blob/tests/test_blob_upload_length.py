# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.

import io
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from azure.storage.blob import BlobClient
from azure.storage.blob.aio import BlobClient as AsyncBlobClient
from azure.storage.blob._upload_helpers import upload_block_blob
from azure.storage.blob.aio._upload_helpers import upload_block_blob as upload_block_blob_async


def _options(client, stream, length):
    return {
        "client": client,
        "stream": stream,
        "overwrite": True,
        "encryption_options": {"key": None},
        "blob_settings": SimpleNamespace(max_single_put_size=1024),
        "headers": {},
        "validate_content": False,
        "max_concurrency": 1,
        "length": length,
    }


@pytest.mark.parametrize("length, expected", [(0, b""), (3, b"sam")])
def test_block_upload_respects_stream_length(length, expected):
    stream = io.BytesIO(b"sample")
    client = Mock()
    upload_block_blob(**_options(client, stream, length))
    client.upload.assert_called_once()
    assert client.upload.call_args.kwargs["body"] == expected
    assert client.upload.call_args.kwargs["content_length"] == length
    assert stream.tell() == length


class _AsyncReader:
    def __init__(self, data):
        self.stream = io.BytesIO(data)

    async def read(self, size=-1):
        return self.stream.read(size)

    def tell(self):
        return self.stream.tell()


@pytest.mark.asyncio
@pytest.mark.parametrize("reader", [io.BytesIO, _AsyncReader])
@pytest.mark.parametrize("length, expected", [(0, b""), (3, b"sam")])
async def test_async_block_upload_respects_stream_length(reader, length, expected):
    stream = reader(b"sample")
    client = Mock()
    client.upload = AsyncMock(return_value={})
    await upload_block_blob_async(**_options(client, stream, length))
    client.upload.assert_awaited_once()
    assert client.upload.call_args.kwargs["body"] == expected
    assert client.upload.call_args.kwargs["content_length"] == length
    assert stream.tell() == length


@pytest.mark.parametrize("length, expected", [(0, b""), (3, b"sam"), (None, b"sample")])
def test_public_blob_client_respects_stream_length(length, expected, monkeypatch):
    # Exercise the Python upload helper even when the native extension is available.
    monkeypatch.setattr("azure.storage.blob._blob_client.try_native_upload", lambda **kwargs: None)
    with BlobClient("https://fixture.invalid", "container", "blob") as client:
        client._client.block_blob.upload = Mock(return_value={})
        stream = io.BytesIO(b"sample")
        client.upload_blob(stream, length=length, overwrite=True)
        kwargs = client._client.block_blob.upload.call_args.kwargs
        assert kwargs["body"] == expected
        assert kwargs["content_length"] == len(expected)
        assert stream.tell() == len(expected)


@pytest.mark.asyncio
@pytest.mark.parametrize("length, expected", [(0, b""), (3, b"sam"), (None, b"sample")])
async def test_public_async_blob_client_respects_stream_length(length, expected):
    async with AsyncBlobClient("https://fixture.invalid", "container", "blob") as client:
        client._client.block_blob.upload = AsyncMock(return_value={})
        stream = io.BytesIO(b"sample")
        await client.upload_blob(stream, length=length, overwrite=True)
        kwargs = client._client.block_blob.upload.call_args.kwargs
        assert kwargs["body"] == expected
        assert kwargs["content_length"] == len(expected)
        assert stream.tell() == len(expected)
